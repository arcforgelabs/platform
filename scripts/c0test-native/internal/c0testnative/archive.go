package c0testnative

import (
	"github.com/opentofu/opentofu/internal/c0testjson"
	"github.com/opentofu/opentofu/internal/configs/configschema"
	"github.com/opentofu/opentofu/internal/plans/planfile"
	"strings"
)

// Do not permit the upstream reader's last-record-wins manifest semantics.
func snapshotBounds(r *planfile.Reader, raw []byte) error {
	var records []struct {
		Key     *string
		Source  string
		Version string
		Dir     string
	}
	if c0testjson.Decode(raw, &records) != nil || len(records) < 1 || len(records) > 128 {
		return refused
	}
	seen := map[string]bool{}
	for _, m := range records {
		if m.Key == nil {
			return refused
		}
		key := *m.Key
		if seen[key] || len(key) > 256 || strings.Trim(key, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-") != "" || len(m.Dir) > 1024 || m.Dir == "" || len(m.Source) > 1024 || len(m.Version) > 128 {
			return refused
		}
		seen[key] = true
	}
	if !seen[""] {
		return refused
	}
	snap, e := r.ReadConfigSnapshot()
	if e != nil || len(snap.Modules) != len(seen) {
		return refused
	}
	for k, m := range snap.Modules {
		if !seen[k] || m == nil || len(m.Files) == 0 || len(m.Files) > 128 {
			return refused
		}
	}
	return nil
}

// Match semantic schema flags, not description/prose representation. The asset
// is fixed at build time; an embedded/caller schema never selects our decoder.
func schemaEqual(a, b *configschema.Block) bool {
	if a == nil || b == nil || len(a.Attributes) != len(b.Attributes) || len(a.BlockTypes) != len(b.BlockTypes) {
		return false
	}
	for k, x := range a.Attributes {
		y := b.Attributes[k]
		if y == nil || x.NestedType != nil || y.NestedType != nil || !x.Type.Equals(y.Type) || x.Required != y.Required || x.Optional != y.Optional || x.Computed != y.Computed || x.Sensitive != y.Sensitive || x.WriteOnly != y.WriteOnly {
			return false
		}
	}
	for k, x := range a.BlockTypes {
		y := b.BlockTypes[k]
		if y == nil || x.Nesting != y.Nesting || x.MinItems != y.MinItems || x.MaxItems != y.MaxItems || !schemaEqual(&x.Block, &y.Block) {
			return false
		}
	}
	return true
}
