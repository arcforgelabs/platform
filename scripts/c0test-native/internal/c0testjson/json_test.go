package c0testjson

import (
	"encoding/json"
	"testing"
)

func TestCanonicalStructNamesAndDataKeys(t *testing.T) {
	var x struct {
		Private   []byte            `json:"private"`
		Sensitive bool              `json:"sensitive"`
		Data      map[string]string `json:"data"`
		Items     []struct {
			Private string `json:"private"`
		} `json:"items"`
	}
	for _, s := range []string{`{"PRIVATE":"U1lOVEhFVElD","private":""}`, `{"SENSITIVE":true,"sensitive":false}`, `{"items":[{"PRIVATE":"hidden","private":""}]}`, `{"private":null}`, `{"sensitive":null}`, `{"private":"U1lOVEhFVElD\n"}`, `{"data":{"x":"1","\u0078":"2"}}`} {
		if Decode([]byte(s), &x) == nil {
			t.Fatal("lossy representation accepted")
		}
	}
	if Decode([]byte(`{"private":"","sensitive":true,"data":{"PRIVATE":"upper","private":"lower"},"items":[{"private":"data-value"}]}`), &x) != nil {
		t.Fatal("canonical fields/data keys refused")
	}
}
func TestInvalidUnicodeBounds(t *testing.T) {
	for _, s := range []string{`{"x":"\ud800"}`, `{"x":"\udc00"}`, `{"x":"\ud800\u1234"}`, "{\"x\":\"\xff\"}"} {
		if Bounds([]byte(s)) == nil {
			t.Fatal("invalid Unicode accepted")
		}
	}
	if Bounds([]byte(`{"x":"\ud83d\ude00"}`)) != nil {
		t.Fatal("valid Unicode refused")
	}
}
func TestRawMessageRequiresExplicitGuard(t *testing.T) {
	var v struct {
		Raw json.RawMessage `json:"raw"`
	}
	if Decode([]byte(`{"Raw":{}}`), &v) == nil {
		t.Fatal("raw field alias accepted")
	}
	if Decode([]byte(`{"raw":{"ARBITRARY_DATA_KEY":true}}`), &v) != nil {
		t.Fatal("opaque data schema fabricated")
	}
}
