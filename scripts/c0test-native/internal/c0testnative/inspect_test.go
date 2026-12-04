package c0testnative

import (
	"github.com/opentofu/opentofu/internal/lang/marks"
	"github.com/zclconf/go-cty/cty"
	"testing"
)

func TestUnknownMarkKindsAndPathBounds(t *testing.T) {
	schema, _, e := Schema()
	if e != nil {
		t.Fatal("fixed schema")
	}
	vals := map[string]cty.Value{}
	for k, ty := range schema.ImpliedType().AttributeTypes() {
		vals[k] = cty.NullVal(ty)
	}
	vals["disk"] = cty.ListValEmpty(schema.ImpliedType().AttributeType("disk").ElementType())
	v := cty.ObjectVal(vals)
	paths := schema.ValueMarks(v, nil, nil)
	if validatePaths(paths, v, schema) != nil {
		t.Fatal("positive schema paths")
	}
	bad := append([]cty.PathValueMarks{}, paths...)
	bad[0].Marks = cty.NewValueMarks(marks.Sensitive, "SECRET-CANARY-C0TEST-UNKNOWN-MARK")
	if validatePaths(bad, v, schema) == nil {
		t.Fatal("unknown kind accepted")
	}
	bad = append([]cty.PathValueMarks{}, paths...)
	bad[0].Marks = cty.NewValueMarks("SECRET-CANARY-C0TEST-UNKNOWN-MARK")
	if validatePaths(bad, v, schema) == nil {
		t.Fatal("non-sensitive kind accepted")
	}
	deep := cty.Path{}
	for i := 0; i < 9; i++ {
		deep = deep.GetAttr("x")
	}
	if _, e = pathKey(deep); e == nil {
		t.Fatal("deep path accepted")
	}
	if jsonBounds([]byte("{\"SECRET-CANARY-C0TEST\":1,\"SECRET-CANARY-C0TEST\":2}")) == nil {
		t.Fatal("duplicate JSON key accepted")
	}
}
