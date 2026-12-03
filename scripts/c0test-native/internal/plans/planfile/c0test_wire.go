// Narrow wire preflight for the separately compiled c0test helper. Stock Core's
// normal reader behavior is unchanged; no existing upstream file is modified.
package planfile

import (
	"errors"
	"fmt"
	"github.com/opentofu/opentofu/internal/plans/internal/planproto"
	"google.golang.org/protobuf/encoding/protowire"
	"google.golang.org/protobuf/proto"
	"google.golang.org/protobuf/reflect/protoreflect"
	"google.golang.org/protobuf/types/dynamicpb"
)

var c0testWireRefused = errors.New("fixed-wire-refusal")

// C0TestValidateWire refuses unknown fields, duplicate singular/oneof/map keys,
// excessive nesting and unknown enum values rather than silently discarding them.
func C0TestValidateWire(name string, b []byte) error {
	var message proto.Message
	switch name {
	case "tfplan":
		message = &planproto.Plan{}
	case "tfschemas":
		message = &planproto.Schemas{}
	default:
		return c0testWireRefused
	}
	nodes := 0
	var scan func([]byte, protoreflect.MessageDescriptor, int) error
	scan = func(b []byte, d protoreflect.MessageDescriptor, depth int) error {
		if depth > 48 {
			return c0testWireRefused
		}
		seen := map[protowire.Number]bool{}
		oneof := map[protoreflect.FullName]bool{}
		keys := map[string]bool{}
		for len(b) > 0 {
			nodes++
			if nodes > 160000 {
				return c0testWireRefused
			}
			number, typ, n := protowire.ConsumeTag(b)
			if n < 0 {
				return c0testWireRefused
			}
			b = b[n:]
			f := d.Fields().ByNumber(protoreflect.FieldNumber(number))
			if f == nil {
				return c0testWireRefused
			}
			if !f.IsList() && !f.IsMap() {
				if seen[number] {
					return c0testWireRefused
				}
				seen[number] = true
			}
			if o := f.ContainingOneof(); o != nil {
				if oneof[o.FullName()] {
					return c0testWireRefused
				}
				oneof[o.FullName()] = true
			}
			size := protowire.ConsumeFieldValue(number, typ, b)
			if size < 0 {
				return c0testWireRefused
			}
			expected := protowire.VarintType
			switch f.Kind() {
			case protoreflect.DoubleKind, protoreflect.Fixed64Kind, protoreflect.Sfixed64Kind:
				expected = protowire.Fixed64Type
			case protoreflect.FloatKind, protoreflect.Fixed32Kind, protoreflect.Sfixed32Kind:
				expected = protowire.Fixed32Type
			case protoreflect.StringKind, protoreflect.BytesKind, protoreflect.MessageKind:
				expected = protowire.BytesType
			case protoreflect.GroupKind:
				return c0testWireRefused
			}
			if typ != expected && !(f.IsList() && f.IsPacked() && typ == protowire.BytesType) {
				return c0testWireRefused
			}
			if f.Kind() == protoreflect.MessageKind {
				if typ != protowire.BytesType {
					return c0testWireRefused
				}
				v, n := protowire.ConsumeBytes(b)
				if n < 0 || scan(v, f.Message(), depth+1) != nil {
					return c0testWireRefused
				}
				if f.IsMap() {
					entry := dynamicpb.NewMessage(f.Message())
					if (proto.UnmarshalOptions{RecursionLimit: 48}).Unmarshal(v, entry) != nil {
						return c0testWireRefused
					}
					key := fmt.Sprintf("%d:%v", number, entry.Get(f.MapKey()).Interface())
					if keys[key] {
						return c0testWireRefused
					}
					keys[key] = true
				}
			} else if f.Kind() == protoreflect.EnumKind {
				check := func(v uint64) bool { return v < 1<<31 && f.Enum().Values().ByNumber(protoreflect.EnumNumber(v)) != nil }
				if typ == protowire.VarintType {
					v, n := protowire.ConsumeVarint(b)
					if n < 0 || !check(v) {
						return c0testWireRefused
					}
				} else if f.IsList() && typ == protowire.BytesType {
					v, n := protowire.ConsumeBytes(b)
					if n < 0 {
						return c0testWireRefused
					}
					for len(v) > 0 {
						x, n := protowire.ConsumeVarint(v)
						if n < 0 || !check(x) {
							return c0testWireRefused
						}
						v = v[n:]
					}
				} else {
					return c0testWireRefused
				}
			}
			b = b[size:]
		}
		return nil
	}
	if scan(b, message.ProtoReflect().Descriptor(), 0) != nil {
		return c0testWireRefused
	}
	if (proto.UnmarshalOptions{RecursionLimit: 48}).Unmarshal(b, message) != nil {
		return c0testWireRefused
	}
	return nil
}
