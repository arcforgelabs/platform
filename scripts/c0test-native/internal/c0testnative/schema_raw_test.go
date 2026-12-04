package c0testnative

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestCapturedSchemaRawPreflight(t *testing.T) {
	original := schemaJSON
	defer func() { schemaJSON = original }()
	for _, kind := range []string{"duplicate-root", "block-alias", "sensitivity-alias"} {
		t.Run(kind, func(t *testing.T) {
			var root map[string]json.RawMessage
			json.Unmarshal(original, &root)
			if kind == "duplicate-root" {
				schemaJSON = append([]byte("{\"instance_schema\":"+string(root["instance_schema"])+","), original[1:]...)
			} else {
				var instance map[string]json.RawMessage
				json.Unmarshal(root["instance_schema"], &instance)
				if kind == "block-alias" {
					instance["Block"] = instance["block"]
				} else {
					instance["block"] = bytes.Replace(instance["block"], []byte("\"sensitive\":"), []byte("\"SENSITIVE\":true,\"sensitive\":"), 1)
				}
				root["instance_schema"], _ = json.Marshal(instance)
				schemaJSON, _ = json.Marshal(root)
			}
			if _, _, e := Schema(); e == nil {
				t.Fatal("noncanonical captured schema accepted")
			}
		})
	}
	schemaJSON = original
	if _, _, e := Schema(); e != nil {
		t.Fatal("original capture refused")
	}
}
