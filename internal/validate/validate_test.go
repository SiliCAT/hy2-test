package validate

import (
	"testing"
	"github.com/SiliCAT/hy2-test/internal/frame"
)

func TestDistinct(t *testing.T) {
	s := frame.Spec{Pattern:"frame",Size:1514,Seed:1}
	v,err := New(s,3)
	if err != nil { t.Fatal(err) }
	v.Observe(s.Bytes(1)); v.Observe(s.Bytes(0)); v.Observe(s.Bytes(2))
	c := v.Result()
	if !c.Pass() || *c.Unique!=3 || *c.Reordered!=1 { t.Fatalf("%+v",c) }
	v.Observe(s.Bytes(2)); v.Observe([]byte{1}); bad:=s.Bytes(0); bad[20]^=1; v.Observe(bad); v.Foreign()
	c=v.Result()
	if c.Pass() || *c.Duplicate!=1 || c.WrongLength!=1 || c.Mismatch!=1 || c.ForeignPeer!=1 { t.Fatalf("%+v",c) }
}

func TestIdentical(t *testing.T) {
	for _, pattern := range []string{"zero","fixed"} {
		s:=frame.Spec{Pattern:pattern,Size:64}
		v,err:=New(s,2); if err!=nil { t.Fatal(err) }
		v.Observe(s.Bytes(0))
		if c:=v.Result(); c.Pass() || c.CountShortfall!=1 { t.Fatalf("%+v",c) }
		v.Observe(s.Bytes(1))
		if c:=v.Result(); !c.Pass() || c.Unique!=nil || c.Duplicate!=nil || c.Reordered!=nil || c.Missing!=nil { t.Fatalf("%+v",c) }
		v.Observe(s.Bytes(2))
		if c:=v.Result(); c.Pass() || c.Excess!=1 { t.Fatalf("%+v",c) }
	}
}
