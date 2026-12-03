package c0testnative

import (
	"encoding/json"
	"github.com/opentofu/opentofu/internal/c0testjson"
)

func cryptoBounds(b []byte) error {
	if jsonBounds(b) != nil {
		return refused
	}
	var env map[string]json.RawMessage
	if c0testjson.Decode(b, &env) != nil || len(env) != 3 {
		return refused
	}
	var version string
	var data []byte
	var meta map[string][]byte
	if c0testjson.Decode(env["encryption_version"], &version) != nil || version != "v0" || c0testjson.Decode(env["encrypted_data"], &data) != nil || len(data) > MaxPlain+64 || c0testjson.Decode(env["meta"], &meta) != nil || len(meta) != 1 {
		return refused
	}
	m, ok := meta["key_provider.pbkdf2.state"]
	if !ok || len(m) > 1024 || jsonBounds(m) != nil {
		return refused
	}
	var raw map[string]json.RawMessage
	if c0testjson.Decode(m, &raw) != nil || len(raw) != 4 {
		return refused
	}
	var iterations, keyLength int
	var hash string
	var salt []byte
	if c0testjson.Decode(raw["iterations"], &iterations) != nil || iterations != 600000 || c0testjson.Decode(raw["key_length"], &keyLength) != nil || keyLength != 32 || c0testjson.Decode(raw["hash_function"], &hash) != nil || hash != "sha512" || c0testjson.Decode(raw["salt"], &salt) != nil || len(salt) != 32 {
		return refused
	}
	return nil
}
