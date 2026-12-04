package c0testnative

import (
	"encoding/json"
	"testing"
)

// Qualified native lane only: never infer these process results from source probes.
func TestReviewR3CheckEnumsProcess(t *testing.T) {
	base := fullFixture(t, "full")
	for _, kind := range []string{"resource", "output", "check", "var"} {
		t.Run("canonical-unknown-"+kind, func(t *testing.T) {
			f := rewrittenFixture(t, base, func(name string, v []byte) []byte {
				if name != "tfstate" && name != "tfstate-prev" {
					return v
				}
				return checkFixture(t, v, kind, "unknown", "unknown")
			})
			assertProcess(t, f, true)
		})
	}
	for _, field := range []string{"kind", "aggregate-status", "object-status"} {
		for _, which := range []string{"both", "previous", "refreshed"} {
			t.Run(field+"/"+which, func(t *testing.T) {
				f := rewrittenFixture(t, base, func(name string, v []byte) []byte {
					if name != "tfstate" && name != "tfstate-prev" {
						return v
					}
					if which == "previous" && name != "tfstate-prev" || which == "refreshed" && name != "tfstate" {
						return v
					}
					kind, status, object := "output", "unknown", "unknown"
					switch field {
					case "kind":
						kind = "future"
					case "aggregate-status":
						status = "future"
					case "object-status":
						object = "future"
					}
					return checkFixture(t, v, kind, status, object)
				})
				assertProcess(t, f, false)
			})
		}
	}
}
func checkFixture(t *testing.T, v []byte, kind, status, object string) []byte {
	t.Helper()
	var root map[string]any
	if json.Unmarshal(v, &root) != nil {
		t.Fatal("synthetic state")
	}
	addr := "output.shared_sensitive"
	switch kind {
	case "resource":
		addr = "linode_instance.synthetic"
	case "check":
		addr = "check.synthetic"
	case "var":
		addr = "var.root"
	}
	root["check_results"] = []any{map[string]any{"object_kind": kind, "config_addr": addr, "status": status, "objects": []any{map[string]any{"object_addr": addr, "status": object}}}}
	out, e := json.Marshal(root)
	if e != nil {
		t.Fatal("synthetic state")
	}
	return out
}
func TestReviewR3ExplicitManifestKeysProcess(t *testing.T) {
	base := fullFixture(t, "full")
	for _, kind := range []string{"missing-root", "missing-child", "null-root"} {
		t.Run(kind, func(t *testing.T) {
			f := rewrittenFixture(t, base, func(name string, v []byte) []byte {
				if name != "tfconfig/modules.json" {
					return v
				}
				var records []map[string]any
				if json.Unmarshal(v, &records) != nil {
					t.Fatal("manifest")
				}
				for _, record := range records {
					key := record["Key"].(string)
					if kind == "missing-root" && key == "" || kind == "missing-child" && key != "" {
						delete(record, "Key")
					}
					if kind == "null-root" && key == "" {
						record["Key"] = nil
					}
				}
				out, e := json.Marshal(records)
				if e != nil {
					t.Fatal("manifest")
				}
				return out
			})
			assertProcess(t, f, false)
		})
	}
}
