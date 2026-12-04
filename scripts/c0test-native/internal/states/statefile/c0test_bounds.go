// Raw-format guard for the separate helper. No existing Core file is changed.
package statefile

import (
	"bytes"
	"encoding/json"
	"errors"
	"github.com/opentofu/opentofu/internal/addrs"
	"github.com/opentofu/opentofu/internal/c0testjson"
	"reflect"
	"strconv"
	"strings"
)

var c0testStateRefused = errors.New("fixed-state-format-refusal")

func rawObject(b []byte) (map[string]json.RawMessage, error) {
	var m map[string]json.RawMessage
	if len(bytes.TrimSpace(b)) == 0 || bytes.TrimSpace(b)[0] != '{' || json.Unmarshal(b, &m) != nil {
		return nil, c0testStateRefused
	}
	return m, nil
}
func rawList(b []byte) ([]json.RawMessage, error) {
	var v []json.RawMessage
	if len(bytes.TrimSpace(b)) == 0 || bytes.TrimSpace(b)[0] != '[' || json.Unmarshal(b, &v) != nil {
		return nil, c0testStateRefused
	}
	return v, nil
}
func rawString(b []byte) (string, error) {
	var v string
	if c0testjson.Decode(b, &v) != nil {
		return "", c0testStateRefused
	}
	return v, nil
}

// C0TestValidateV4 examines EVERY raw serialized resource/instance in BOTH saved
// snapshots before Core can select modern attributes, fold names or attach marks.
func C0TestValidateV4(src []byte) error {
	if c0testjson.Validate(src, &stateV4{}, reflect.TypeOf(stateVersionV4{})) != nil {
		return c0testStateRefused
	}
	root, e := rawObject(src)
	if e != nil || !bytes.Equal(bytes.TrimSpace(root["version"]), []byte("4")) {
		return c0testStateRefused
	}
	if _, ok := root["serial"]; !ok {
		return c0testStateRefused
	}
	outputs, e := rawObject(root["outputs"])
	if e != nil || len(outputs) > 1024 {
		return c0testStateRefused
	}
	version, e := rawString(root["terraform_version"])
	if e != nil || version != "1.13.1" {
		return c0testStateRefused
	}
	lineage, e := rawString(root["lineage"])
	if e != nil || lineage == "" || len(lineage) > 256 {
		return c0testStateRefused
	}
	resources, e := rawList(root["resources"])
	if e != nil || len(resources) > 4096 {
		return c0testStateRefused
	}
	seenResources := map[string]bool{}
	count := 0
	for _, blob := range resources {
		res, e := rawObject(blob)
		if e != nil {
			return c0testStateRefused
		}
		if _, ok := res["each"]; ok {
			return c0testStateRefused
		}
		mode, e := rawString(res["mode"])
		if e != nil || (mode != "managed" && mode != "data") {
			return c0testStateRefused
		}
		typ, e := rawString(res["type"])
		if e != nil {
			return c0testStateRefused
		}
		name, e := rawString(res["name"])
		if e != nil {
			return c0testStateRefused
		}
		module := ""
		if v, ok := res["module"]; ok {
			module, e = rawString(v)
			if e != nil {
				return c0testStateRefused
			}
		}
		address := typ + "." + name
		if mode == "data" {
			address = "data." + address
		}
		if module != "" {
			address = module + "." + address
		}
		addr, d := addrs.ParseAbsResourceStr(address)
		if d.HasErrors() || addr.String() != address || seenResources[address] {
			return c0testStateRefused
		}
		seenResources[address] = true
		rp := ""
		if v, ok := res["provider"]; ok {
			rp, e = rawString(v)
			if e != nil {
				return c0testStateRefused
			}
			p, d := addrs.ParseAbsProviderConfigStr(rp)
			if d.HasErrors() || p.String() != rp {
				return c0testStateRefused
			}
		}
		instances, e := rawList(res["instances"])
		if e != nil || len(instances) < 1 {
			return c0testStateRefused
		}
		seenInstances := map[string]bool{}
		for _, raw := range instances {
			count++
			if count > 4096 {
				return c0testStateRefused
			}
			in, e := rawObject(raw)
			if e != nil {
				return c0testStateRefused
			}
			if _, ok := in["schema_version"]; !ok {
				return c0testStateRefused
			}
			// Presence, including null/empty, is rejected, not normalized away.
			if _, ok := in["attributes_flat"]; ok {
				return c0testStateRefused
			}
			if _, ok := in["identity"]; ok {
				return c0testStateRefused
			}
			if _, ok := in["identity_schema_version"]; ok {
				return c0testStateRefused
			}
			_, e = rawObject(in["attributes"])
			if e != nil {
				return c0testStateRefused
			}
			if v, ok := in["private"]; ok {
				p, e := rawString(v)
				if e != nil || p != "" {
					return c0testStateRefused
				}
			}
			if v, ok := in["deposed"]; ok {
				p, e := rawString(v)
				if e != nil || p != "" {
					return c0testStateRefused
				}
			}
			ip := ""
			if v, ok := in["provider"]; ok {
				ip, e = rawString(v)
				if e != nil || rp != "" {
					return c0testStateRefused
				}
				p, k, d := addrs.ParseAbsProviderConfigInstanceStr(ip)
				if d.HasErrors() {
					return c0testStateRefused
				}
				canonical := p.String()
				if k != addrs.NoKey {
					canonical += k.String()
				}
				if canonical != ip {
					return c0testStateRefused
				}
			}
			if rp == "" && ip == "" {
				return c0testStateRefused
			}
			key := "none"
			if v, ok := in["index_key"]; ok {
				v = bytes.TrimSpace(v)
				if len(v) > 0 && v[0] == '"' {
					x, e := rawString(v)
					if e != nil || len(x) > 128 {
						return c0testStateRefused
					}
					key = "string:" + strconv.Quote(x)
				} else {
					n, e := strconv.ParseInt(string(v), 10, 64)
					if e != nil || n < 0 || n > 1<<53-1 {
						return c0testStateRefused
					}
					key = "int:" + strconv.FormatInt(n, 10)
				}
			}
			if seenInstances[key] {
				return c0testStateRefused
			}
			seenInstances[key] = true
			if paths, ok := in["sensitive_attributes"]; ok {
				if c0testRawPaths(paths, in["attributes"]) != nil {
					return c0testStateRefused
				}
			}
		}
	}
	if checks, ok := root["check_results"]; ok {
		if c0testRawCheckResults(checks) != nil {
			return c0testStateRefused
		}
	}
	// Only after the raw constraints may the stock typed representation be read.
	var native stateV4
	if c0testjson.Decode(src, &native, reflect.TypeOf(stateVersionV4{})) != nil || len(native.RootOutputs) > 1024 || len(native.CheckResults) > 4096 {
		return c0testStateRefused
	}
	return nil
}

// Validate exact selector shape and existence against UNMARKED raw attributes.
// Schema-specific exact path set comparison also precedes obj.Decode in caller.
func c0testRawPaths(src []byte, attributes json.RawMessage) error {
	paths, e := rawList(src)
	if e != nil || len(paths) > 256 {
		return c0testStateRefused
	}
	seen := []string{}
	for _, path := range paths {
		steps, e := rawList(path)
		if e != nil || len(steps) < 1 || len(steps) > 8 {
			return c0testStateRefused
		}
		current := attributes
		key := ""
		for _, blob := range steps {
			var step struct {
				Type  string          `json:"type"`
				Value json.RawMessage `json:"value"`
			}
			if c0testjson.Decode(blob, &step) != nil {
				return c0testStateRefused
			}
			m, e := rawObject(blob)
			if e != nil || len(m) != 2 {
				return c0testStateRefused
			}
			switch step.Type {
			case "get_attr":
				name, e := rawString(step.Value)
				if e != nil || name == "" || len(name) > 128 {
					return c0testStateRefused
				}
				obj, e := rawObject(current)
				if e != nil {
					return c0testStateRefused
				}
				v, ok := obj[name]
				if !ok {
					return c0testStateRefused
				}
				current = v
				key += "/a" + strconv.Quote(name)
			case "index":
				var dynamic struct {
					Type  string          `json:"type"`
					Value json.RawMessage `json:"value"`
				}
				if c0testjson.Decode(step.Value, &dynamic) != nil {
					return c0testStateRefused
				}
				m, e := rawObject(step.Value)
				if e != nil || len(m) != 2 {
					return c0testStateRefused
				}
				if dynamic.Type == "string" {
					name, e := rawString(dynamic.Value)
					if e != nil || len(name) > 128 {
						return c0testStateRefused
					}
					obj, e := rawObject(current)
					if e != nil {
						return c0testStateRefused
					}
					v, ok := obj[name]
					if !ok {
						return c0testStateRefused
					}
					current = v
					key += "/s" + strconv.Quote(name)
				} else if dynamic.Type == "number" {
					n, e := strconv.ParseInt(string(bytes.TrimSpace(dynamic.Value)), 10, 64)
					if e != nil || n < 0 || n > 1<<53-1 {
						return c0testStateRefused
					}
					list, e := rawList(current)
					if e != nil || n >= int64(len(list)) {
						return c0testStateRefused
					}
					current = list[n]
					key += "/n" + strconv.FormatInt(n, 10)
				} else {
					return c0testStateRefused
				}
			default:
				return c0testStateRefused
			}
		}
		for _, prior := range seen {
			if prior == key || strings.HasPrefix(prior, key+"/") || strings.HasPrefix(key, prior+"/") {
				return c0testStateRefused
			}
		}
		seen = append(seen, key)
	}
	return nil
}
