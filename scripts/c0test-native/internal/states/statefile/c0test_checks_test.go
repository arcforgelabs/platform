package statefile

import (
	"encoding/json"
	"fmt"
	"testing"
)

func TestC0TestRawCheckEnums(t *testing.T) {
	value := func(kind, aggregate, object string) json.RawMessage {
		return json.RawMessage(fmt.Sprintf(`[{"object_kind":%q,"config_addr":"output.synthetic","status":%q,"objects":[{"object_addr":"output.synthetic","status":%q}]}]`, kind, aggregate, object))
	}
	for _, kind := range []string{"resource", "output", "check", "var"} {
		for _, aggregate := range []string{"pass", "fail", "error", "unknown"} {
			for _, object := range []string{"pass", "fail", "error", "unknown"} {
				if c0testRawCheckResults(value(kind, aggregate, object)) != nil {
					t.Fatal("canonical enum refused")
				}
			}
		}
	}
	for _, bad := range []string{"future", "", "UNKNOWN"} {
		for field := 0; field < 3; field++ {
			kind, aggregate, object := "output", "unknown", "unknown"
			switch field {
			case 0:
				kind = bad
			case 1:
				aggregate = bad
			case 2:
				object = bad
			}
			if c0testRawCheckResults(value(kind, aggregate, object)) == nil {
				t.Fatal("unsupported enum accepted")
			}
		}
	}
	for _, empty := range []string{"null", "[]"} {
		if c0testRawCheckResults(json.RawMessage(empty)) != nil {
			t.Fatal("canonical empty checks refused")
		}
	}
}
