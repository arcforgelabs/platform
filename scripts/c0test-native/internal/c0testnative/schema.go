package c0testnative

import (
	"encoding/json"
	"fmt"
	"github.com/opentofu/opentofu/internal/configs/configschema"
	ctyjson "github.com/zclconf/go-cty/cty/json"
)

type capturedAttribute struct {
	Description        string          `json:"description"`
	DescriptionKind    string          `json:"description_kind"`
	Type               json.RawMessage `json:"type"`
	NestedType         json.RawMessage `json:"nested_type"`
	Required           bool            `json:"required"`
	Optional           bool            `json:"optional"`
	Computed           bool            `json:"computed"`
	Sensitive          bool            `json:"sensitive"`
	WriteOnly          bool            `json:"write_only"`
	Deprecated         bool            `json:"deprecated"`
	DeprecationMessage string          `json:"deprecation_message"`
}
type capturedNested struct {
	Nesting string        `json:"nesting_mode"`
	Block   capturedBlock `json:"block"`
	Min     int           `json:"min_items"`
	Max     int           `json:"max_items"`
}
type capturedBlock struct {
	Description        string                       `json:"description"`
	DescriptionKind    string                       `json:"description_kind"`
	Attributes         map[string]capturedAttribute `json:"attributes"`
	Blocks             map[string]capturedNested    `json:"block_types"`
	Deprecated         bool                         `json:"deprecated"`
	DeprecationMessage string                       `json:"deprecation_message"`
}

func nativeBlock(in capturedBlock) (*configschema.Block, error) {
	b := &configschema.Block{Attributes: map[string]*configschema.Attribute{}, BlockTypes: map[string]*configschema.NestedBlock{}, Deprecated: in.Deprecated, DeprecationMessage: in.DeprecationMessage}
	for name, a := range in.Attributes {
		if len(a.NestedType) > 0 {
			return nil, fmt.Errorf("unsupported nested attribute in captured schema: %s", name)
		}
		ty, err := ctyjson.UnmarshalType(a.Type)
		if err != nil {
			return nil, err
		}
		b.Attributes[name] = &configschema.Attribute{Type: ty, Required: a.Required, Optional: a.Optional, Computed: a.Computed, Sensitive: a.Sensitive, WriteOnly: a.WriteOnly, Deprecated: a.Deprecated, DeprecationMessage: a.DeprecationMessage}
	}
	for name, n := range in.Blocks {
		child, err := nativeBlock(n.Block)
		if err != nil {
			return nil, err
		}
		modes := map[string]configschema.NestingMode{"single": configschema.NestingSingle, "group": configschema.NestingGroup, "list": configschema.NestingList, "set": configschema.NestingSet, "map": configschema.NestingMap}
		mode, ok := modes[n.Nesting]
		if !ok {
			return nil, fmt.Errorf("unknown nesting %s", n.Nesting)
		}
		b.BlockTypes[name] = &configschema.NestedBlock{Block: *child, Nesting: mode, MinItems: n.Min, MaxItems: n.Max}
	}
	return b, nil
}
