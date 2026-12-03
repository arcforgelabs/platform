package c0testnative

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"github.com/opentofu/opentofu/internal/addrs"
	"github.com/opentofu/opentofu/internal/configs/configload"
	"github.com/opentofu/opentofu/internal/depsfile"
	"github.com/opentofu/opentofu/internal/lang/marks"
	"github.com/opentofu/opentofu/internal/plans"
	"github.com/opentofu/opentofu/internal/plans/planfile"
	"github.com/opentofu/opentofu/internal/providers"
	"github.com/opentofu/opentofu/internal/states"
	"github.com/opentofu/opentofu/internal/states/statefile"
	"github.com/zclconf/go-cty/cty"
	"golang.org/x/sys/unix"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

//go:embed customers-lock.hcl
var fixtureLock []byte

const fixtureKey = "SYNTHETIC-INTERFACE-ONLY-$" + "{not_evaluated}-NEVER-LIVE"

func object(ty cty.Type) cty.Value {
	m := map[string]cty.Value{}
	for k, t := range ty.AttributeTypes() {
		m[k] = cty.NullVal(t)
	}
	return cty.ObjectVal(m)
}
func attr(v cty.Value, k string, x cty.Value) cty.Value {
	m := v.AsValueMap()
	m[k] = x
	return cty.ObjectVal(m)
}

type fixture struct {
	cipher []byte
	owner  OwnerFrame
}

func fullFixture(t *testing.T, kind string) fixture {
	t.Helper()
	schema, ver, e := Schema()
	if e != nil {
		t.Fatal("schema")
	}
	ps := providers.Schema{Version: ver, Block: schema}
	addr, d := addrs.ParseAbsResourceInstanceStr(FixedAddress)
	if d.HasErrors() {
		t.Fatal("address")
	}
	pa := addrs.AbsProviderConfig{Module: addrs.RootModule, Provider: addrs.MustParseProviderSourceString(FixedProvider)}
	diskTy := schema.ImpliedType().AttributeType("disk")
	el := attr(object(diskTy.ElementType()), "label", cty.StringVal("synthetic-fixture"))
	el = attr(el, "root_pass", cty.NullVal(cty.String))
	el = attr(el, "stackscript_data", cty.MapValEmpty(cty.String))
	count := 2
	if kind == "max64" {
		count = 64
	}
	if kind == "over64" {
		count = 65
	}
	if kind == "zero" {
		count = 0
	}
	elems := make([]cty.Value, count)
	for i := range elems {
		elems[i] = el
	}
	disk := cty.ListValEmpty(diskTy.ElementType())
	if count > 0 {
		disk = cty.ListVal(elems)
	}
	before := attr(attr(object(schema.ImpliedType()), "disk", disk), "id", cty.StringVal("123456"))
	after := attr(object(schema.ImpliedType()), "disk", cty.UnknownVal(diskTy))
	if kind == "partial" {
		after = attr(after, "disk", cty.ListVal([]cty.Value{attr(el, "root_pass", cty.UnknownVal(cty.String))}))
	}
	if kind == "known-null" {
		after = attr(after, "disk", cty.NullVal(diskTy))
	}
	if kind == "known-empty" {
		after = attr(after, "disk", cty.ListValEmpty(diskTy.ElementType()))
	}
	overlay := func(v cty.Value) cty.Value { return v.MarkWithPaths(schema.ValueMarks(v, nil, nil)) }
	raw := plans.ResourceInstanceChange{Addr: addr, PrevRunAddr: addr, ProviderAddr: pa, Change: plans.Change{Action: plans.DeleteThenCreate, Before: overlay(before), After: overlay(after)}}
	target, e := raw.Encode(&ps)
	if e != nil {
		t.Fatal("encode")
	}
	switch kind {
	case "missing-path":
		target.BeforeValMarks = target.BeforeValMarks[1:]
	case "duplicate-path":
		target.BeforeValMarks = append(target.BeforeValMarks, target.BeforeValMarks[0])
	case "ancestor-path":
		target.BeforeValMarks = append(target.BeforeValMarks, cty.PathValueMarks{Path: cty.GetAttrPath("disk"), Marks: cty.NewValueMarks(marks.Sensitive)})
	case "after-mark":
		target.AfterValMarks = append(target.AfterValMarks, cty.PathValueMarks{Path: cty.GetAttrPath("disk"), Marks: cty.NewValueMarks(marks.Sensitive)})
	case "wrong-provider":
		target.ProviderAddr.Alias = "unreviewed"
	case "wrong-action":
		target.Action = plans.Update
	case "private-change":
		target.Private = []byte("SYNTHETIC-PRIVATE-UNSUPPORTED")
	}
	sideAddr := addr
	sideAddr.Resource.Resource.Name = "unrelated"
	sideValue := attr(before, "id", cty.StringVal("654321"))
	side := plans.ResourceInstanceChange{Addr: sideAddr, PrevRunAddr: sideAddr, ProviderAddr: pa, Change: plans.Change{Action: plans.NoOp, Before: overlay(sideValue), After: overlay(sideValue)}}
	sideSrc, e := side.Encode(&ps)
	if e != nil {
		t.Fatal("side")
	}
	state := func(serial uint64, previous bool) *statefile.File {
		s := states.NewState()
		for _, av := range []struct {
			a addrs.AbsResourceInstance
			v cty.Value
		}{{addr, before}, {sideAddr, sideValue}} {
			v := av.v
			if previous && kind == "different-previous" {
				v = attr(v, "label", cty.StringVal("previous-refreshed-difference"))
			}
			src, e := (&states.ResourceInstanceObject{Value: overlay(v), Status: states.ObjectReady}).Encode(schema.ImpliedType(), uint64(ver), 0)
			if e != nil {
				t.Fatal("state")
			}
			if kind == "private-state" && av.a.String() == sideAddr.String() {
				src.Private = []byte("SYNTHETIC-PRIVATE-UNSUPPORTED")
			}
			if kind == "state-path" && av.a.String() == addr.String() {
				src.AttrSensitivePaths = src.AttrSensitivePaths[1:]
			}
			s.EnsureModule(av.a.Module).SetResourceInstanceCurrent(av.a.Resource, src, pa, addrs.NoKey)
		}
		s.RootModule().OutputValues["shared_sensitive"] = &states.OutputValue{Addr: addrs.OutputValue{Name: "shared_sensitive"}.Absolute(addrs.RootModuleInstance), Value: cty.StringVal("SYNTHETIC-OUTPUT-CANARY"), Sensitive: true}
		return statefile.New(s, "synthetic-shared-state-generation", serial)
	}
	backend, e := plans.NewDynamicValue(cty.ObjectVal(map[string]cty.Value{"bucket": cty.StringVal("synthetic-no-backend-access")}), cty.DynamicPseudoType)
	if e != nil {
		t.Fatal("backend")
	}
	vv, e := plans.NewDynamicValue(cty.StringVal("SYNTHETIC-ROOT-INPUT"), cty.DynamicPseudoType)
	if e != nil {
		t.Fatal("variable")
	}
	out := plans.OutputChange{Addr: addrs.OutputValue{Name: "shared_sensitive"}.Absolute(addrs.RootModuleInstance), Sensitive: true, Change: plans.Change{Action: plans.Update, Before: cty.StringVal("before"), After: cty.StringVal("after")}}
	outSrc, e := out.Encode()
	if e != nil {
		t.Fatal("output")
	}
	p := &plans.Plan{UIMode: plans.NormalMode, Changes: &plans.Changes{Resources: []*plans.ResourceInstanceChangeSrc{sideSrc, target}, Outputs: []*plans.OutputChangeSrc{outSrc}}, VariableValues: map[string]plans.DynamicValue{"root": vv}, Backend: plans.Backend{Type: "s3", Config: backend, Workspace: "default"}, Timestamp: time.Date(2026, 12, 4, 0, 0, 0, 0, time.UTC)}
	if kind == "drift" {
		p.DriftedResources = []*plans.ResourceInstanceChangeSrc{sideSrc}
	}
	snap := configload.NewEmptySnapshot()
	snap.Modules[""] = &configload.SnapshotModule{Dir: "/synthetic/reviewed/tofu/customers", Files: map[string][]byte{"main.tf": []byte("variable \"root\" { type = string }\n"), "settings.tf.json": []byte("{\"locals\":{\"synthetic\":true}}")}}
	snap.Modules["gateway.host"] = &configload.SnapshotModule{Dir: "/synthetic/reviewed/tofu/modules/host", SourceAddr: "../host", Files: map[string][]byte{"main.tf": []byte("locals { synthetic = true }\n")}}
	enc, e := Encryption(fixtureKey)
	if e != nil {
		t.Fatal("encryption")
	}
	filename := filepath.Join(t.TempDir(), "fixture.cipher")
	locks, ld := depsfile.LoadLocksFromBytes(fixtureLock, "fixed-reviewed-lock")
	if ld.HasErrors() {
		t.Fatal("reviewed lock")
	}
	e = planfile.Create(filename, planfile.CreateArgs{ConfigSnapshot: snap, PreviousRunStateFile: state(17, true), StateFile: state(18, false), Plan: p, DependencyLocks: locks, Schemas: map[addrs.Provider]providers.ProviderSchema{pa.Provider: {ResourceTypes: map[string]providers.Schema{"linode_instance": ps}}}}, enc.Plan())
	if e != nil {
		t.Fatal("create")
	}
	cipher, e := os.ReadFile(filename)
	if e != nil {
		t.Fatal("read")
	}
	plain, e := enc.Plan().DecryptPlan(cipher)
	if e != nil {
		t.Fatal("decrypt")
	}
	zr, e := zip.NewReader(bytes.NewReader(plain), int64(len(plain)))
	if e != nil {
		t.Fatal("archive")
	}
	members := map[string][]byte{}
	for _, f := range zr.File {
		if f.Name != "tfplan" {
			r, e := f.Open()
			if e != nil {
				t.Fatal("open")
			}
			members[f.Name], e = io.ReadAll(r)
			r.Close()
			if e != nil {
				t.Fatal("member")
			}
		}
	}
	h := sha256.Sum256(cipher)
	return fixture{cipher, OwnerFrame{Version: 1, Passphrase: fixtureKey, OldID: "123456", CipherSHA256: hex.EncodeToString(h[:]), Members: members}}
}
func inspectFixture(t *testing.T, f fixture) error {
	t.Helper()
	frame, e := json.Marshal(f.owner)
	if e != nil {
		t.Fatal("frame")
	}
	a, e := memfd(f.cipher)
	if e != nil {
		t.Fatal("fd")
	}
	b, e := memfd(frame)
	if e != nil {
		t.Fatal("fd")
	}
	return Inspect(a, b)
}
func TestProductionFullPlan(t *testing.T) {
	for _, name := range []string{"full", "zero", "max64", "different-previous", "drift", "over64", "partial", "known-null", "known-empty", "missing-path", "duplicate-path", "ancestor-path", "after-mark", "wrong-provider", "wrong-action", "private-change", "private-state", "state-path"} {
		t.Run(name, func(t *testing.T) {
			f := fullFixture(t, name)
			want := name == "full" || name == "zero" || name == "max64" || name == "different-previous" || name == "drift"
			if (inspectFixture(t, f) == nil) != want {
				t.Fatal("wrong fixed decision")
			}
		})
	}
}
func TestProductionOwnerCorrespondence(t *testing.T) {
	f := fullFixture(t, "full")
	for _, name := range []string{"same-cipher-control", "other-key", "other-id", "other-cipher", "missing-source", "changed-source", "changed-full-state", "extra-member"} {
		t.Run(name, func(t *testing.T) {
			g := f
			g.owner.Members = map[string][]byte{}
			for k, v := range f.owner.Members {
				g.owner.Members[k] = append([]byte{}, v...)
			}
			switch name {
			case "other-key":
				g.owner.Passphrase = "SYNTHETIC-WRONG-KEY-NEVER-LIVE"
			case "other-id":
				g.owner.OldID = "999"
			case "other-cipher":
				g.owner.CipherSHA256 = "0000000000000000000000000000000000000000000000000000000000000000"
			case "missing-source":
				delete(g.owner.Members, "tfconfig/m-/main.tf")
			case "changed-source":
				g.owner.Members["tfconfig/m-/main.tf"] = []byte("locals { changed = true }")
			case "changed-full-state":
				g.owner.Members["tfstate"] = bytes.ReplaceAll(g.owner.Members["tfstate"], []byte("654321"), []byte("654322"))
			case "extra-member":
				g.owner.Members["tfconfig/m-/other.tf"] = []byte("locals {}")
			}
			if (inspectFixture(t, g) == nil) != (name == "same-cipher-control") {
				t.Fatal("wrong correspondence decision")
			}
		})
	}
}
func TestProductionCommandSealedFD(t *testing.T) {
	binary := os.Getenv("C0TEST_TEST_HELPER")
	if binary == "" {
		t.Skip("build owner must supply freshly built helper")
	}
	f := fullFixture(t, "full")
	frame, _ := json.Marshal(f.owner)
	for _, name := range []string{"sealed", "mutable-frame", "mutable-plan", "unknown-field", "extra-arg", "plaintext"} {
		t.Run(name, func(t *testing.T) {
			a := append([]byte{}, f.cipher...)
			b := append([]byte{}, frame...)
			if name == "unknown-field" {
				b = append([]byte("{\"unexpected\":true,"), b[1:]...)
			}
			if name == "plaintext" {
				enc, _ := Encryption(fixtureKey)
				a, _ = enc.Plan().DecryptPlan(a)
			}
			makeFD := func(data []byte, mutable bool) *os.File {
				fd, e := unix.MemfdCreate("synthetic-input", unix.MFD_ALLOW_SEALING)
				if e != nil {
					t.Fatal("fd")
				}
				file := os.NewFile(uintptr(fd), "synthetic")
				if _, e = file.Write(data); e != nil {
					t.Fatal("write")
				}
				if !mutable {
					_, e = unix.FcntlInt(uintptr(fd), unix.F_ADD_SEALS, unix.F_SEAL_WRITE|unix.F_SEAL_GROW|unix.F_SEAL_SHRINK|unix.F_SEAL_SEAL)
					if e != nil {
						t.Fatal("seal")
					}
				}
				return file
			}
			plan := makeFD(a, name == "mutable-plan")
			defer plan.Close()
			owner := makeFD(b, name == "mutable-frame")
			defer owner.Close()
			r, w, e := os.Pipe()
			if e != nil {
				t.Fatal("pipe")
			}
			defer r.Close()
			c := exec.Command(binary)
			if name == "extra-arg" {
				c.Args = append(c.Args, "not-admitted")
			}
			c.Env = []string{"PATH=/nonexistent"}
			c.ExtraFiles = []*os.File{plan, owner, w}
			var stdout, stderr bytes.Buffer
			c.Stdout = &stdout
			c.Stderr = &stderr
			e = c.Run()
			w.Close()
			out, _ := io.ReadAll(io.LimitReader(r, 256))
			want := "{\"version\":1,\"effective_paths\":false,\"code\":\"REFUSED\"}\n"
			if name == "sealed" {
				want = "{\"version\":1,\"effective_paths\":true,\"code\":\"EFFECTIVE_PATHS_ONLY\"}\n"
			}
			if e != nil || string(out) != want || stdout.Len() != 0 || stderr.Len() != 0 {
				t.Fatalf("process result mismatch: %v %q", e, out)
			}
		})
	}
}

func TestProductionArchiveRefusals(t *testing.T) {
	base := fullFixture(t, "full")
	enc, _ := Encryption(fixtureKey)
	plain, _ := enc.Plan().DecryptPlan(base.cipher)
	for _, name := range []string{"unknown-plan-field", "unknown-schema-field", "duplicate-member", "traversal", "invalid-hcl", "unknown-state-field", "duplicate-state-field", "duplicate-module", "missing-lock", "empty-lock", "wrong-lock-version", "malformed-schema"} {
		t.Run(name, func(t *testing.T) {
			var b bytes.Buffer
			zw := zip.NewWriter(&b)
			zr, _ := zip.NewReader(bytes.NewReader(plain), int64(len(plain)))
			owner := base.owner
			owner.Members = map[string][]byte{}
			for _, f := range zr.File {
				r, _ := f.Open()
				v, _ := io.ReadAll(r)
				r.Close()
				key := f.Name
				if name == "missing-lock" && key == ".terraform.lock.hcl" {
					continue
				}
				if name == "unknown-plan-field" && key == "tfplan" {
					v = append(v, 0xf8, 0xa7, 0x01, 0x01)
				}
				if name == "unknown-schema-field" && key == "tfschemas" {
					v = append(v, 0xf8, 0xa7, 0x01, 0x01)
				}
				if name == "malformed-schema" && key == "tfschemas" {
					v = []byte("SYNTHETIC-MALFORMED")
				}
				if name == "invalid-hcl" && key == "tfconfig/m-/main.tf" {
					v = []byte("variable \"unterminated")
				}
				if name == "unknown-state-field" && key == "tfstate" {
					v = append([]byte("{\"future_field\":true,"), v[1:]...)
				}
				if name == "duplicate-state-field" && key == "tfstate" {
					v = append([]byte("{\"serial\":0,"), v[1:]...)
				}
				if name == "duplicate-module" && key == "tfconfig/modules.json" {
					var records []map[string]any
					json.Unmarshal(v, &records)
					records = append(records, records[0])
					v, _ = json.Marshal(records)
				}
				if name == "empty-lock" && key == ".terraform.lock.hcl" {
					v = []byte("# empty synthetic lock\n")
				}
				if name == "wrong-lock-version" && key == ".terraform.lock.hcl" {
					v = bytes.ReplaceAll(v, []byte("4.7.0"), []byte("4.8.0"))
				}
				w, _ := zw.Create(key)
				w.Write(v)
				if key != "tfplan" {
					owner.Members[key] = v
				}
				if name == "duplicate-member" && key == "tfplan" {
					w, _ = zw.Create(key)
					w.Write(v)
				}
			}
			if name == "traversal" {
				w, _ := zw.Create("../forbidden.tf")
				w.Write([]byte("locals {}"))
				owner.Members["../forbidden.tf"] = []byte("locals {}")
			}
			zw.Close()
			cipher, e := enc.Plan().EncryptPlan(b.Bytes())
			if e != nil {
				t.Fatal("encrypt mutation")
			}
			h := sha256.Sum256(cipher)
			owner.CipherSHA256 = hex.EncodeToString(h[:])
			if inspectFixture(t, fixture{cipher, owner}) == nil {
				t.Fatal("unsupported artifact accepted")
			}
		})
	}
}
