// Exact-key JSON preflight, before encoding/json's case-folding struct decoder.
// Maps retain user data keys; only schema-owned struct fields are constrained.
package c0testjson

import (
	"bytes"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"reflect"
	"strconv"
	"strings"
	"unicode/utf8"
)

var refused = errors.New("raw-json-refused")
var rawType = reflect.TypeOf(json.RawMessage{})

// Bounds rejects duplicate decoded keys, invalid UTF-8/surrogates, trailing data
// and excessive shape BEFORE any typed decoding or RawMessage normalization.
func Bounds(b []byte) error {
	if !utf8.Valid(b) || !surrogates(b) {
		return refused
	}
	d := json.NewDecoder(bytes.NewReader(b))
	d.UseNumber()
	nodes := 0
	var walk func(int) error
	walk = func(depth int) error {
		nodes++
		if depth > 48 || nodes > 160000 {
			return refused
		}
		t, e := d.Token()
		if e != nil {
			return refused
		}
		if x, ok := t.(json.Delim); ok {
			switch x {
			case '{':
				seen := map[string]bool{}
				for d.More() {
					k, e := d.Token()
					s, ok := k.(string)
					if e != nil || !ok || len(s) > 4096 || seen[s] {
						return refused
					}
					seen[s] = true
					if walk(depth+1) != nil {
						return refused
					}
				}
				t, e = d.Token()
				if e != nil || t != json.Delim('}') {
					return refused
				}
			case '[':
				for d.More() {
					if walk(depth+1) != nil {
						return refused
					}
				}
				t, e = d.Token()
				if e != nil || t != json.Delim(']') {
					return refused
				}
			default:
				return refused
			}
		} else if s, ok := t.(string); ok && len(s) > 64<<20 {
			return refused
		}
		return nil
	}
	if walk(0) != nil {
		return refused
	}
	if _, e := d.Token(); e != io.EOF {
		return refused
	}
	return nil
}
func surrogates(b []byte) bool {
	quoted := false
	for i := 0; i < len(b); i++ {
		if b[i] == '"' {
			quoted = !quoted
			continue
		}
		if !quoted || b[i] != '\\' {
			continue
		}
		i++
		if i >= len(b) {
			return false
		}
		if b[i] != 'u' {
			continue
		}
		if i+4 >= len(b) {
			return false
		}
		n, e := strconv.ParseUint(string(b[i+1:i+5]), 16, 16)
		if e != nil {
			return false
		}
		i += 4
		if n >= 0xdc00 && n <= 0xdfff {
			return false
		}
		if n >= 0xd800 && n <= 0xdbff {
			if i+6 >= len(b) || b[i+1] != '\\' || b[i+2] != 'u' {
				return false
			}
			low, e := strconv.ParseUint(string(b[i+3:i+7]), 16, 16)
			if e != nil || low < 0xdc00 || low > 0xdfff {
				return false
			}
			i += 6
		}
	}
	return !quoted
}

// Decode permits only exact declared JSON field names (including nested structs
// in maps/slices). opaque types require separately checked raw contracts.
func Validate(b []byte, out any, opaque ...reflect.Type) error {
	if Bounds(b) != nil {
		return refused
	}
	t := reflect.TypeOf(out)
	if t == nil || t.Kind() != reflect.Pointer {
		return refused
	}
	skip := map[reflect.Type]bool{}
	for _, x := range opaque {
		skip[x] = true
	}
	if keys(bytes.TrimSpace(b), t.Elem(), skip) != nil {
		return refused
	}
	return nil
}
func Decode(b []byte, out any, opaque ...reflect.Type) error {
	if Validate(b, out, opaque...) != nil || json.Unmarshal(b, out) != nil {
		return refused
	}
	return nil
}
func keys(b []byte, t reflect.Type, skip map[reflect.Type]bool) error {
	if t == rawType || skip[t] {
		return nil
	}
	if t.Kind() == reflect.Pointer {
		if bytes.Equal(b, []byte("null")) {
			return nil
		}
		return keys(b, t.Elem(), skip)
	}
	switch t.Kind() {
	case reflect.Struct:
		var m map[string]json.RawMessage
		if len(b) == 0 || b[0] != '{' || json.Unmarshal(b, &m) != nil {
			return refused
		}
		fields := map[string]reflect.Type{}
		for i := 0; i < t.NumField(); i++ {
			f := t.Field(i)
			if !f.IsExported() {
				continue
			}
			name := strings.Split(f.Tag.Get("json"), ",")[0]
			if name == "-" {
				continue
			}
			if name == "" {
				name = f.Name
			}
			fields[name] = f.Type
		}
		for k, v := range m {
			x, ok := fields[k]
			if !ok || keys(bytes.TrimSpace(v), x, skip) != nil {
				return refused
			}
		}
	case reflect.Map:
		if bytes.Equal(b, []byte("null")) {
			return nil
		}
		var m map[string]json.RawMessage
		if t.Key().Kind() != reflect.String || len(b) == 0 || b[0] != '{' || json.Unmarshal(b, &m) != nil {
			return refused
		}
		for _, v := range m {
			if keys(bytes.TrimSpace(v), t.Elem(), skip) != nil {
				return refused
			}
		}
	case reflect.Slice, reflect.Array:
		if t.Elem().Kind() == reflect.Uint8 {
			var s string
			if len(b) == 0 || b[0] != '"' || json.Unmarshal(b, &s) != nil {
				return refused
			}
			v, e := base64.StdEncoding.Strict().DecodeString(s)
			if e != nil || base64.StdEncoding.EncodeToString(v) != s {
				return refused
			}
			return nil
		}
		if bytes.Equal(b, []byte("null")) {
			return nil
		}
		var list []json.RawMessage
		if len(b) == 0 || b[0] != '[' || json.Unmarshal(b, &list) != nil {
			return refused
		}
		for _, v := range list {
			if keys(bytes.TrimSpace(v), t.Elem(), skip) != nil {
				return refused
			}
		}
	case reflect.String:
		if len(b) == 0 || b[0] != '"' {
			return refused
		}
	case reflect.Bool:
		if !bytes.Equal(b, []byte("true")) && !bytes.Equal(b, []byte("false")) {
			return refused
		}
	case reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32, reflect.Int64:
		if _, e := strconv.ParseInt(string(b), 10, t.Bits()); e != nil {
			return refused
		}
	case reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32, reflect.Uint64:
		if _, e := strconv.ParseUint(string(b), 10, t.Bits()); e != nil {
			return refused
		}
	case reflect.Interface: // Explicit structural raw guards must constrain any.
	default:
		return refused
	}
	return nil
}
