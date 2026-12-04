// Regression contract from independent review F1/F2/F3. All inputs synthetic.
package c0testnative

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"os/exec"
	"testing"
	"time"
)

func rewrittenFixture(t *testing.T, base fixture, change func(string, []byte) []byte) fixture {
	t.Helper()
	enc, e := Encryption(fixtureKey)
	if e != nil {
		t.Fatal("encryption")
	}
	plain, e := enc.Plan().DecryptPlan(base.cipher)
	if e != nil {
		t.Fatal("decrypt")
	}
	var out bytes.Buffer
	zw := zip.NewWriter(&out)
	zr, e := zip.NewReader(bytes.NewReader(plain), int64(len(plain)))
	if e != nil {
		t.Fatal("archive")
	}
	owner := base.owner
	owner.Members = map[string][]byte{}
	for _, f := range zr.File {
		rd, e := f.Open()
		if e != nil {
			t.Fatal("read")
		}
		v, e := io.ReadAll(rd)
		rd.Close()
		if e != nil {
			t.Fatal("read")
		}
		v = change(f.Name, v)
		w, e := zw.Create(f.Name)
		if e != nil {
			t.Fatal("write")
		}
		if _, e = w.Write(v); e != nil {
			t.Fatal("write")
		}
		if f.Name != "tfplan" {
			owner.Members[f.Name] = v
		}
	}
	if zw.Close() != nil {
		t.Fatal("archive")
	}
	cipher, e := enc.Plan().EncryptPlan(out.Bytes())
	if e != nil {
		t.Fatal("encrypt")
	}
	h := sha256.Sum256(cipher)
	owner.CipherSHA256 = hex.EncodeToString(h[:])
	return fixture{cipher, owner}
}
func runNativeProcess(t *testing.T, cipher, frame []byte, want bool) {
	t.Helper()
	binary := os.Getenv("C0TEST_TEST_HELPER")
	if binary == "" {
		t.Fatal("mandatory fresh production helper not supplied")
	}
	makeFD := func(v []byte) *os.File {
		fd, e := memfd(v)
		if e != nil {
			t.Fatal("sealed input")
		}
		return os.NewFile(uintptr(fd), "synthetic-sealed")
	}
	plan := makeFD(cipher)
	defer plan.Close()
	owner := makeFD(frame)
	defer owner.Close()
	r, w, e := os.Pipe()
	if e != nil {
		t.Fatal("pipe")
	}
	defer r.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	c := exec.CommandContext(ctx, binary)
	c.Env = []string{}
	c.ExtraFiles = []*os.File{plan, owner, w}
	var stdout, stderr bytes.Buffer
	c.Stdout = &stdout
	c.Stderr = &stderr
	e = c.Run()
	w.Close()
	out, _ := io.ReadAll(io.LimitReader(r, 256))
	expected := "{\"version\":1,\"effective_paths\":false,\"code\":\"REFUSED\"}\n"
	if want {
		expected = "{\"version\":1,\"effective_paths\":true,\"code\":\"EFFECTIVE_PATHS_ONLY\"}\n"
	}
	if e != nil || ctx.Err() != nil || string(out) != expected || stdout.Len() != 0 || stderr.Len() != 0 {
		t.Fatal("fixed result/exit/silence contract failed")
	}
}
func assertProcess(t *testing.T, f fixture, want bool) {
	t.Helper()
	frame, e := json.Marshal(f.owner)
	if e != nil {
		t.Fatal("frame")
	}
	runNativeProcess(t, f.cipher, frame, want)
}
func rawStateMutation(t *testing.T, v []byte, kind, who string) []byte {
	t.Helper()
	var root map[string]any
	if json.Unmarshal(v, &root) != nil {
		t.Fatal("state")
	}
	switch kind {
	case "output-sensitive-alias":
		o := root["outputs"].(map[string]any)["shared_sensitive"].(map[string]any)
		o["SENSITIVE"] = true
		o["sensitive"] = false
	case "root-resources-alias":
		root["RESOURCES"] = root["resources"]
	case "state-serial-alias":
		root["SERIAL"] = 99
	case "state-version3":
		root["version"] = 3
	}
	if kind == "output-sensitive-alias" || kind == "root-resources-alias" || kind == "state-serial-alias" || kind == "state-version3" {
		out, _ := json.Marshal(root)
		return out
	}
	for _, rv := range root["resources"].([]any) {
		res := rv.(map[string]any)
		wanted := "gateway"
		if who == "sibling" {
			wanted = "unrelated"
		}
		if res["name"] != wanted {
			continue
		}
		if kind == "resource-instances-alias" {
			res["INSTANCES"] = res["instances"]
			continue
		}
		if kind == "state-null-instances" {
			res["instances"] = nil
			continue
		}
		for _, iv := range res["instances"].([]any) {
			in := iv.(map[string]any)
			switch kind {
			case "state-private-case-alias":
				in["PRIVATE"] = "U1lOVEhFVElDLVBSSVZBVEU="
				in["private"] = ""
			case "state-path-case-alias":
				original := in["sensitive_attributes"]
				in["SENSITIVE_ATTRIBUTES"] = append(append([]any{}, original.([]any)...), []any{map[string]any{"type": "get_attr", "value": "extra"}})
				in["sensitive_attributes"] = original
			case "state-path-unknown-field":
				for _, pv := range in["sensitive_attributes"].([]any) {
					p := pv.([]any)
					if len(p) > 0 {
						p[0].(map[string]any)["future_path_selector"] = "ignored"
					}
				}
			case "state-flat-and-json":
				in["attributes_flat"] = map[string]any{"id": "999"}
			case "flat-null":
				in["attributes_flat"] = nil
			case "flat-only":
				in["attributes_flat"] = map[string]any{"id": "999"}
				delete(in, "attributes")
			case "attrs-null":
				in["attributes"] = nil
			case "private-null":
				in["private"] = nil
			case "identity":
				in["identity"] = map[string]any{"id": "synthetic"}
				in["identity_schema_version"] = 0
			case "instance-index-fraction":
				in["index_key"] = 0.5
			case "instance-unknown":
				in["future_instance_selector"] = true
			case "provider-conflict", "state-provider-alias-override":
				in["provider"] = "provider[\"registry.opentofu.org/linode/linode\"].unreviewed"
			case "paths-null":
				in["sensitive_attributes"] = nil
			default:
				paths := in["sensitive_attributes"].([]any)
				path := paths[0].([]any)
				step := path[0].(map[string]any)
				switch kind {
				case "step-type-alias":
					step["TYPE"] = "get_attr"
				case "step-value-alias":
					step["VALUE"] = "extra"
				case "step-unknown":
					step["future_path_selector"] = "ignored"
				case "step-missing":
					delete(step, "type")
				case "step-bad-type":
					step["type"] = "future_selector"
				case "step-bad-value":
					step["value"] = 42
				case "path-null":
					paths[0] = nil
				case "path-empty":
					paths[0] = []any{}
				default:
					found := false
					for _, pv := range paths {
						for _, sv := range pv.([]any) {
							st := sv.(map[string]any)
							if st["type"] != "index" {
								continue
							}
							index := st["value"].(map[string]any)
							found = true
							switch kind {
							case "index-extra-field":
								index["future_selector"] = true
							case "index-case-alias":
								index["TYPE"] = index["type"]
							case "index-fraction":
								index["value"] = 0.5
							case "index-negative":
								index["value"] = -1
							case "index-null":
								index["value"] = nil
							case "index-bool":
								index["type"] = "bool"
								index["value"] = true
							case "index-string-number":
								index["value"] = "0"
							default:
								t.Fatal("unhandled mutation")
							}
						}
					}
					if !found {
						t.Fatal("no real index step")
					}
				}
			}
		}
	}
	out, e := json.Marshal(root)
	if e != nil {
		t.Fatal("mutation")
	}
	return out
}
func TestReviewRawStateProcess(t *testing.T) {
	base := fullFixture(t, "full")
	t.Run("canonical-control", func(t *testing.T) { assertProcess(t, base, true) })
	type probe struct{ kind, who, which string }
	probes := []probe{}
	// Exact four determining reviewer probes, including both individual snapshots
	// and an unrelated sibling resource in every scope. Never a host-only patch.
	for _, kind := range []string{"state-private-case-alias", "state-path-case-alias", "state-path-unknown-field", "state-flat-and-json"} {
		for _, who := range []string{"host", "sibling"} {
			for _, which := range []string{"both", "previous", "refreshed"} {
				probes = append(probes, probe{kind, who, which})
			}
		}
	}
	for _, kind := range []string{"step-type-alias", "step-value-alias", "step-unknown", "step-missing", "step-bad-type", "step-bad-value", "path-null", "path-empty", "paths-null", "index-extra-field", "index-case-alias", "index-fraction", "index-negative", "index-null", "index-bool", "index-string-number", "flat-null", "flat-only", "attrs-null", "private-null", "identity", "instance-index-fraction", "instance-unknown", "provider-conflict", "output-sensitive-alias", "resource-instances-alias", "root-resources-alias", "state-serial-alias", "state-version3", "state-null-instances", "state-provider-alias-override"} {
		probes = append(probes, probe{kind, "host", "both"})
	}
	for _, kind := range []string{"flat-null", "index-extra-field", "private-null", "instance-index-fraction"} {
		probes = append(probes, probe{kind, "sibling", "both"})
	}
	for _, p := range probes {
		t.Run(p.kind+"/"+p.who+"/"+p.which, func(t *testing.T) {
			f := rewrittenFixture(t, base, func(name string, v []byte) []byte {
				if name != "tfstate" && name != "tfstate-prev" {
					return v
				}
				if p.which == "previous" && name != "tfstate-prev" || p.which == "refreshed" && name != "tfstate" {
					return v
				}
				return rawStateMutation(t, v, p.kind, p.who)
			})
			assertProcess(t, f, false)
		})
	}
}
func TestReviewOtherRepresentationsProcess(t *testing.T) {
	base := fullFixture(t, "full")
	for _, kind := range []string{"manifest-key-alias", "manifest-dir-lowercase", "manifest-source-alias", "config-json-duplicate", "config-json-invalid-utf8"} {
		t.Run(kind, func(t *testing.T) {
			f := rewrittenFixture(t, base, func(name string, v []byte) []byte {
				if name == "tfconfig/modules.json" {
					var records []map[string]any
					json.Unmarshal(v, &records)
					switch kind {
					case "manifest-key-alias":
						records[0]["key"] = records[0]["Key"]
					case "manifest-dir-lowercase":
						records[0]["dir"] = records[0]["Dir"]
						delete(records[0], "Dir")
					case "manifest-source-alias":
						records[0]["source"] = "synthetic-unreviewed-source"
					}
					v, _ = json.Marshal(records)
				}
				if name == "tfconfig/m-/settings.tf.json" {
					if kind == "config-json-duplicate" {
						return []byte("{\"locals\":{},\"\\u006cocals\":{}}")
					}
					if kind == "config-json-invalid-utf8" {
						return []byte("{\"locals\":{\"x\":\"\xff\"}}")
					}
				}
				return v
			})
			assertProcess(t, f, false)
		})
	}
	for _, kind := range []string{"frame-case-alias", "frame-noncanonical", "crypto-case-alias", "crypto-noncanonical", "crypto-metadata-alias"} {
		t.Run(kind, func(t *testing.T) {
			f := base
			frame, _ := json.Marshal(f.owner)
			if kind == "frame-case-alias" {
				frame = append([]byte("{\"VERSION\":1,"), frame[1:]...)
			} else if kind == "frame-noncanonical" {
				frame = bytes.Replace(frame, []byte("\"version\""), []byte("\"Version\""), 1)
			} else {
				var env map[string]json.RawMessage
				json.Unmarshal(f.cipher, &env)
				switch kind {
				case "crypto-case-alias":
					env["META"] = env["meta"]
				case "crypto-noncanonical":
					env["Encryption_Version"] = env["encryption_version"]
					delete(env, "encryption_version")
				case "crypto-metadata-alias":
					var meta map[string][]byte
					json.Unmarshal(env["meta"], &meta)
					var data map[string]json.RawMessage
					json.Unmarshal(meta["key_provider.pbkdf2.state"], &data)
					data["ITERATIONS"] = data["iterations"]
					meta["key_provider.pbkdf2.state"], _ = json.Marshal(data)
					env["meta"], _ = json.Marshal(meta)
				}
				f.cipher, _ = json.Marshal(env)
				h := sha256.Sum256(f.cipher)
				f.owner.CipherSHA256 = hex.EncodeToString(h[:])
				frame, _ = json.Marshal(f.owner)
			}
			runNativeProcess(t, f.cipher, frame, false)
		})
	}
}
