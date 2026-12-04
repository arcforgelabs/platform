// Fixed private saved-plan evidence parser. This package grants no admission authority.
package c0testnative

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
	"github.com/hashicorp/hcl/v2/hclwrite"
	hcljson "github.com/hashicorp/hcl/v2/json"
	"github.com/opentofu/opentofu/internal/addrs"
	"github.com/opentofu/opentofu/internal/c0testjson"
	"github.com/opentofu/opentofu/internal/configs"
	"github.com/opentofu/opentofu/internal/configs/configschema"
	"github.com/opentofu/opentofu/internal/encryption"
	encconfig "github.com/opentofu/opentofu/internal/encryption/config"
	"github.com/opentofu/opentofu/internal/encryption/keyprovider/pbkdf2"
	"github.com/opentofu/opentofu/internal/encryption/method/aesgcm"
	"github.com/opentofu/opentofu/internal/encryption/registry/lockingencryptionregistry"
	"github.com/opentofu/opentofu/internal/lang/marks"
	"github.com/opentofu/opentofu/internal/plans"
	"github.com/opentofu/opentofu/internal/plans/planfile"
	"github.com/opentofu/opentofu/internal/providers"
	"github.com/opentofu/opentofu/internal/states/statefile"
	"github.com/zclconf/go-cty/cty"
	ctyjson "github.com/zclconf/go-cty/cty/json"
	"golang.org/x/sys/unix"
	"io"
	"os"
	"path"
	"strconv"
	"strings"
)

const MaxCipher = 32 << 20
const MaxPlain = 16 << 20
const MaxMember = 4 << 20
const MaxExpanded = 16 << 20
const MaxDisks = 64
const FixedAddress = "module.gateway[\"c0test\"].module.host.linode_instance.gateway"
const FixedProvider = "registry.opentofu.org/linode/linode"

//go:embed encryption.hcl
var encryptionHCL string

// OwnerFrame is private: no content or digest is ever returned. Members contains
// the EXACT full archive member bytes independently acquired/validated by the
// owning custody boundary, except tfplan; CipherSHA256 binds the same ciphertext.
// It is not a registration API, caller verdict, or independently trusted ticket.
type OwnerFrame struct {
	Version      int               `json:"version"`
	Passphrase   string            `json:"passphrase"`
	OldID        string            `json:"old_id"`
	CipherSHA256 string            `json:"cipher_sha256"`
	Members      map[string][]byte `json:"members"`
}

//go:embed c0test-host-native.json
var schemaJSON []byte
var refused = errors.New("fixed-refusal")

func Schema() (*configschema.Block, int64, error) {
	var v map[string]json.RawMessage
	if c0testjson.Decode(schemaJSON, &v) != nil {
		return nil, 0, refused
	}
	var obj map[string]json.RawMessage
	if c0testjson.Decode(v["instance_schema"], &obj) != nil {
		return nil, 0, refused
	}
	var block capturedBlock
	var ver int64
	if len(obj) != 2 || c0testjson.Decode(obj["block"], &block) != nil || c0testjson.Decode(obj["version"], &ver) != nil {
		return nil, 0, refused
	}
	b, e := nativeBlock(block)
	return b, ver, e
}
func Encryption(passphrase string) (encryption.Encryption, error) {
	if len(passphrase) < 16 || len(passphrase) > 4096 {
		return nil, refused
	}
	// HCL token construction escapes interpolation and quotes. Only a single
	// fixed source expression is substituted; no caller HCL or evaluator exists.
	literal := string(hclwrite.TokensForValue(cty.StringVal(passphrase)).Bytes())
	if strings.Count(encryptionHCL, "var.state_passphrase") != 1 {
		return nil, refused
	}
	source := strings.Replace(encryptionHCL, "var.state_passphrase", literal, 1)
	cfg, d := encconfig.LoadConfigFromString("fixed-customers-encryption", source)
	if d.HasErrors() || cfg.State == nil || cfg.Plan == nil || !cfg.State.Enforced || !cfg.Plan.Enforced || cfg.State.Fallback != nil || cfg.Plan.Fallback != nil || cfg.Remote != nil || len(cfg.KeyProviderConfigs) != 1 || len(cfg.MethodConfigs) != 1 {
		return nil, refused
	}
	reg := lockingencryptionregistry.New()
	if reg.RegisterKeyProvider(pbkdf2.New()) != nil || reg.RegisterMethod(aesgcm.New()) != nil {
		return nil, refused
	}
	call := configs.NewStaticModuleCall(addrs.RootModule, hcl.Range{}, nil, "/fixed-no-files", "default")
	enc, d := encryption.New(context.Background(), reg, cfg, configs.NewStaticEvaluator(nil, nil, call))
	if d.HasErrors() {
		return nil, refused
	}
	return enc, nil
}

func sealed(fd int, max int) ([]byte, error) {
	// Establish immutability FIRST. Stat obtained before seals can be stale.
	want := unix.F_SEAL_WRITE | unix.F_SEAL_GROW | unix.F_SEAL_SHRINK | unix.F_SEAL_SEAL
	got, e := unix.FcntlInt(uintptr(fd), unix.F_GET_SEALS, 0)
	if e != nil || got&want != want {
		return nil, refused
	}
	var st unix.Stat_t
	if unix.Fstat(fd, &st) != nil || st.Mode&unix.S_IFMT != unix.S_IFREG || st.Size <= 0 || st.Size > int64(max) {
		return nil, refused
	}
	f := os.NewFile(uintptr(fd), "fixed-input")
	defer f.Close()
	b := make([]byte, int(st.Size))
	n, e := f.ReadAt(b, 0)
	if e != nil || n != len(b) {
		return nil, refused
	}
	// No prefix-only acceptance: verify the immutable extent is fully consumed.
	var tail [1]byte
	n, e = f.ReadAt(tail[:], st.Size)
	if n != 0 || e != io.EOF {
		return nil, refused
	}
	return b, nil
}

func jsonBounds(b []byte) error { return c0testjson.Bounds(b) }

func archiveBounds(b []byte, expected map[string][]byte) error {
	if len(b) > MaxPlain || len(expected) < 4 || len(expected) > 512 {
		return refused
	}
	z, e := zip.NewReader(bytes.NewReader(b), int64(len(b)))
	if e != nil || len(z.File) > 513 || len(z.File) != len(expected)+1 {
		return refused
	}
	seen := map[string]bool{}
	total := 0
	for _, f := range z.File {
		name := f.Name
		if name == "" || len(name) > 512 || strings.ContainsAny(name, "\\\x00") || path.IsAbs(name) || path.Clean(name) != name || strings.Contains(name, "../") || strings.HasPrefix(name, "../") || seen[name] || f.FileInfo().IsDir() || f.Mode()&os.ModeSymlink != 0 || f.UncompressedSize64 > MaxMember || f.Flags&1 != 0 {
			return refused
		}
		seen[name] = true
		allowed := name == "tfplan" || name == "tfstate" || name == "tfstate-prev" || name == "tfconfig/modules.json" || name == ".terraform.lock.hcl" || name == "tfschemas"
		if strings.HasPrefix(name, "tfconfig/m-") {
			rel := strings.TrimPrefix(name, "tfconfig/m-")
			module, file := path.Split(rel)
			key := strings.TrimSuffix(module, "/")
			allowed = module != "" && strings.Trim(key, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-") == "" && (strings.HasSuffix(file, ".tf") || strings.HasSuffix(file, ".tf.json"))
		}
		if !allowed || (f.Method != zip.Store && f.Method != zip.Deflate) || (f.CompressedSize64 > 0 && f.UncompressedSize64 > f.CompressedSize64*256) {
			return refused
		}
		r, e := f.Open()
		if e != nil {
			return refused
		}
		v, e := io.ReadAll(io.LimitReader(r, MaxMember+1))
		r.Close()
		if e != nil || len(v) > MaxMember || len(v) != int(f.UncompressedSize64) {
			return refused
		}
		if (name == "tfplan" || name == "tfschemas") && planfile.C0TestValidateWire(name, v) != nil {
			return refused
		}
		total += len(v)
		if total > MaxExpanded {
			return refused
		}
		if name != "tfplan" {
			want, ok := expected[name]
			if !ok || !bytes.Equal(v, want) {
				return refused
			}
		}
		if (name == "tfstate" || name == "tfstate-prev") && statefile.C0TestValidateV4(v) != nil {
			return refused
		}
		if name == "tfstate" || name == "tfstate-prev" || name == "tfconfig/modules.json" {
			if jsonBounds(v) != nil {
				return refused
			}
		}
		if strings.HasSuffix(name, ".tf.json") {
			if jsonBounds(v) != nil {
				return refused
			}
			_, d := hcljson.Parse(v, "fixed-config")
			if d.HasErrors() {
				return refused
			}
		} else if strings.HasSuffix(name, ".tf") || name == ".terraform.lock.hcl" {
			_, d := hclsyntax.ParseConfig(v, "fixed-config", hcl.InitialPos)
			if d.HasErrors() {
				return refused
			}
		}
	}
	for _, name := range []string{"tfplan", "tfstate", "tfstate-prev", "tfconfig/modules.json", ".terraform.lock.hcl"} {
		if !seen[name] {
			return refused
		}
	}
	return nil
}
func memfd(b []byte) (int, error) {
	fd, e := unix.MemfdCreate("fixed-validated", unix.MFD_CLOEXEC|unix.MFD_ALLOW_SEALING)
	if e != nil {
		return -1, refused
	}
	if n, e := unix.Write(fd, b); e != nil || n != len(b) {
		unix.Close(fd)
		return -1, refused
	}
	if _, e = unix.FcntlInt(uintptr(fd), unix.F_ADD_SEALS, unix.F_SEAL_WRITE|unix.F_SEAL_GROW|unix.F_SEAL_SHRINK|unix.F_SEAL_SEAL); e != nil {
		unix.Close(fd)
		return -1, refused
	}
	return fd, nil
}
func boundedValue(v cty.Value) error {
	nodes := 0
	var visit func(cty.Value, int) error
	visit = func(v cty.Value, d int) error {
		nodes++
		if nodes > 10000 || d > 20 {
			return refused
		}
		v, _ = v.Unmark()
		if !v.IsKnown() || v.IsNull() {
			return nil
		}
		t := v.Type()
		if t.IsObjectType() || t.IsMapType() || t.IsListType() || t.IsTupleType() || t.IsSetType() {
			it := v.ElementIterator()
			for it.Next() {
				_, x := it.Element()
				if visit(x, d+1) != nil {
					return refused
				}
			}
		}
		return nil
	}
	return visit(v, 0)
}
func pathKey(p cty.Path) (string, error) {
	if len(p) > 8 {
		return "", refused
	}
	var b strings.Builder
	for _, s := range p {
		switch s := s.(type) {
		case cty.GetAttrStep:
			if len(s.Name) > 64 {
				return "", refused
			}
			b.WriteString("." + s.Name)
		case cty.IndexStep:
			if !s.Key.IsKnown() || s.Key.IsNull() || s.Key.IsMarked() {
				return "", refused
			}
			if s.Key.Type() == cty.Number {
				n, acc := s.Key.AsBigFloat().Int64()
				if acc != 0 || n < 0 || n > MaxDisks {
					return "", refused
				}
				b.WriteString("[" + strconv.FormatInt(n, 10) + "]")
			} else if s.Key.Type() == cty.String {
				if len(s.Key.AsString()) > 64 {
					return "", refused
				}
				b.WriteString("[" + strconv.Quote(s.Key.AsString()) + "]")
			} else {
				return "", refused
			}
		default:
			return "", refused
		}
	}
	return b.String(), nil
}
func validatePaths(actual []cty.PathValueMarks, v cty.Value, schema *configschema.Block) error {
	if len(actual) > 256 {
		return refused
	}
	plain, _ := v.UnmarkDeepWithPaths()
	expected := schema.ValueMarks(plain, nil, nil)
	want := map[string]bool{}
	for _, p := range expected {
		if len(p.Marks) != 1 || !p.Marks.Has(marks.Sensitive) {
			return refused
		}
		k, e := pathKey(p.Path)
		if e != nil {
			return refused
		}
		want[k] = true
	}
	seen := map[string]bool{}
	for _, p := range actual {
		if len(p.Marks) != 1 || !p.Marks.Has(marks.Sensitive) {
			return refused
		}
		k, e := pathKey(p.Path)
		if e != nil || seen[k] || !want[k] {
			return refused
		}
		seen[k] = true
		if _, e = p.Path.Apply(plain); e != nil {
			return refused
		}
	}
	if len(seen) != len(want) {
		return refused
	}
	return nil
}
func Inspect(planFD, configFD int) error {
	cfg, e := sealed(configFD, 32<<20)
	if e != nil || jsonBounds(cfg) != nil {
		return refused
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(cfg, &fields) != nil || len(fields) != 5 {
		return refused
	}
	for _, name := range []string{"version", "passphrase", "old_id", "cipher_sha256", "members"} {
		if _, ok := fields[name]; !ok {
			return refused
		}
	}
	var owner OwnerFrame
	if c0testjson.Decode(cfg, &owner) != nil || owner.Version != 1 || len(owner.OldID) < 1 || len(owner.OldID) > 20 || strings.Trim(owner.OldID, "0123456789") != "" || owner.OldID[0] == '0' {
		return refused
	}
	cipher, e := sealed(planFD, MaxCipher)
	if e != nil {
		return refused
	}
	h := sha256.Sum256(cipher)
	if len(owner.CipherSHA256) != 64 || hex.EncodeToString(h[:]) != owner.CipherSHA256 || cryptoBounds(cipher) != nil {
		return refused
	}
	enc, e := Encryption(owner.Passphrase)
	if e != nil {
		return refused
	}
	plain, e := enc.Plan().DecryptPlan(cipher)
	if e != nil || bytes.Equal(plain, cipher) || archiveBounds(plain, owner.Members) != nil {
		return refused
	}
	fd, e := memfd(plain)
	if e != nil {
		return refused
	}
	defer unix.Close(fd)
	reader, e := planfile.Open("/proc/self/fd/"+strconv.Itoa(fd), encryption.PlanEncryptionDisabled())
	if e != nil {
		return refused
	}
	// Internal plaintext opener is reached only after enforced decrypt, bounds,
	// exact member correspondence and same-blob binding. No plaintext API exists.
	if snapshotBounds(reader, owner.Members["tfconfig/modules.json"]) != nil {
		return refused
	}
	locks, diags := reader.ReadDependencyLocks()
	if locks == nil || diags.HasErrors() {
		return refused
	}

	selection := locks.Provider(addrs.MustParseProviderSourceString(FixedProvider))
	if selection == nil || selection.Version().String() != "4.7.0" || len(selection.AllHashes()) == 0 {
		return refused
	}
	p, e := reader.ReadPlan()
	if e != nil || p.Errored || p.UIMode != plans.NormalMode || p.Changes == nil || len(p.Changes.Resources) > 4096 || len(p.Changes.Outputs) > 1024 || len(p.DriftedResources) > 4096 || len(p.VariableValues) > 512 {
		return refused
	}
	// Non-target resources, outputs, root variables and drift remain present.
	// Their full reset obligations belong to U2; this result endorses none of them.
	var r *plans.ResourceInstanceChangeSrc
	for _, x := range p.Changes.Resources {
		if x == nil || len(x.Private) != 0 {
			return refused
		}
		if x.Addr.String() == FixedAddress {
			if r != nil {
				return refused
			}
			r = x
		}
	}
	for _, x := range p.DriftedResources {
		if x == nil || len(x.Private) != 0 {
			return refused
		}
	}
	if r == nil || r.PrevRunAddr.String() != FixedAddress || r.ProviderAddr.String() != "provider["+strconv.Quote(FixedProvider)+"]" || r.Action != plans.DeleteThenCreate || r.DeposedKey != "" || r.Importing != nil {
		return refused
	}
	schema, version, e := Schema()
	if e != nil {
		return refused
	}
	ps := providers.Schema{Version: version, Block: schema}
	if _, ok := owner.Members["tfschemas"]; ok {
		embedded, e := reader.ReadSchemas()
		if e != nil {
			return refused
		}
		host, ok := embedded[addrs.MustParseProviderSourceString(FixedProvider)]
		if !ok {
			return refused
		}
		instance, ok := host.ResourceTypes["linode_instance"]
		if !ok || instance.Version != version || !schemaEqual(instance.Block, schema) {
			return refused
		}
	}
	before, e := r.Before.Decode(schema.ImpliedType())
	if e != nil {
		return refused
	}
	after, e := r.After.Decode(schema.ImpliedType())
	if e != nil {
		return refused
	}
	if boundedValue(before) != nil || boundedValue(after) != nil || !before.IsKnown() || before.IsNull() || !after.IsKnown() || after.IsNull() {
		return refused
	}
	disk := before.GetAttr("disk")
	if !disk.IsKnown() || disk.IsNull() || !disk.IsWhollyKnown() || disk.LengthInt() > MaxDisks {
		return refused
	}
	afterDisk := after.GetAttr("disk")
	if afterDisk.IsKnown() || !afterDisk.Type().Equals(schema.ImpliedType().AttributeType("disk")) || !before.GetAttr("id").RawEquals(cty.StringVal(owner.OldID)) {
		return refused
	}
	// Stored path evidence MUST be checked before native typed reattachment.
	if validatePaths(r.BeforeValMarks, before, schema) != nil || validatePaths(r.AfterValMarks, after, schema) != nil {
		return refused
	}
	typed, e := r.Decode(&ps)
	if e != nil || boundedValue(typed.Before) != nil || boundedValue(typed.After) != nil {
		return refused
	}
	for _, which := range []int{0, 1} {
		var state *statefile.File
		if which == 0 {
			state, e = reader.ReadPrevStateFile()
		} else {
			state, e = reader.ReadStateFile()
		}
		// Both entire serialized snapshots already matched independent owner bytes.
		// No fictional fixed serial/equality relation: U2 proves each generation.
		if e != nil || state == nil || state.State == nil || state.Lineage == "" || len(state.Lineage) > 256 {
			return refused
		}
		count := 0
		for _, m := range state.State.Modules {
			for _, res := range m.Resources {
				for _, inst := range res.Instances {
					count++
					if count > 4096 || len(inst.Deposed) != 0 || inst.Current == nil || len(inst.Current.Private) != 0 {
						return refused
					}
				}
			}
		}
		addr, d := addrs.ParseAbsResourceInstanceStr(FixedAddress)
		if d.HasErrors() {
			return refused
		}
		inst := state.State.ResourceInstance(addr)
		if inst == nil || inst.Current == nil || len(inst.Deposed) != 0 {
			return refused
		}
		obj := inst.Current
		if obj.SchemaVersion != uint64(version) || obj.AttrsFlat != nil || len(obj.Private) != 0 {
			return refused
		}
		resource := state.State.Resource(addr.ContainingResource())
		if resource == nil || resource.ProviderConfig.String() != "provider["+strconv.Quote(FixedProvider)+"]" {
			return refused
		}
		// Decode only unmarked JSON attributes; raw selectors were preflighted for
		// every serialized instance before native state preparation.
		value, e := ctyjson.Unmarshal(obj.AttrsJSON, schema.ImpliedType())
		if e != nil || boundedValue(value) != nil {
			return refused
		}
		if !value.IsWhollyKnown() || value.IsNull() || !value.GetAttr("id").RawEquals(cty.StringVal(owner.OldID)) || validatePaths(obj.AttrSensitivePaths, value, schema) != nil {
			return refused
		}
		// Only now may native typed mark attachment run. No source bytes rewritten.
		decoded, e := obj.Decode(schema.ImpliedType())
		if e != nil || boundedValue(decoded.Value) != nil {
			return refused
		}
		plain, _ := decoded.Value.UnmarkDeepWithPaths()
		if !plain.RawEquals(value) {
			return refused
		}
		sd := value.GetAttr("disk")
		if sd.IsNull() || sd.LengthInt() > MaxDisks {
			return refused
		}
		// Refreshed state is the before value. Previous snapshot may legitimately
		// differ, but remains fully owner-bound and separately path-checked.
		if which == 1 && !value.RawEquals(before) {
			return refused
		}
	}
	return nil
}
