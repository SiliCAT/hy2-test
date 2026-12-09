// Package validate compares received bytes against a finite expected corpus.
package validate

import (
	"bytes"
	"crypto/sha256"
	"fmt"

	"github.com/SiliCAT/hy2-test/internal/frame"
)

type Counts struct {
	Expected int `json:"expected"`
	Raw int `json:"raw_received"`
	Valid int `json:"valid_received"`
	Unique *int `json:"unique_valid"`
	Duplicate *int `json:"duplicate"`
	Reordered *int `json:"reordered"`
	Missing *int `json:"missing_unique"`
	CountShortfall int `json:"count_shortfall"`
	Excess int `json:"excess_count"`
	WrongLength int `json:"wrong_length"`
	Mismatch int `json:"content_mismatch_or_unknown"`
	ForeignPeer int `json:"foreign_peer"`
}

type Validator struct {
	spec frame.Spec
	counts Counts
	expected map[[32]byte]uint64
	seen map[uint64]bool
	highest uint64
	haveHighest bool
}

func New(spec frame.Spec, count int) (*Validator, error) {
	if err := spec.Validate(); err != nil {
		return nil, err
	}
	if count <= 0 {
		return nil, fmt.Errorf("count must be positive")
	}
	v := &Validator{spec: spec, counts: Counts{Expected: count}}
	if spec.Distinct() {
		v.counts.Unique = new(int)
		v.counts.Duplicate = new(int)
		v.counts.Reordered = new(int)
		v.counts.Missing = new(int)
		v.expected = make(map[[32]byte]uint64)
		v.seen = make(map[uint64]bool)
		for i := 0; i < count; i++ {
			h := sha256.Sum256(spec.Bytes(uint64(i)))
			if _, ok := v.expected[h]; ok {
				return nil, fmt.Errorf("non-unique generated corpus at sequence %d", i)
			}
			v.expected[h] = uint64(i)
		}
	}
	return v, nil
}

func (v *Validator) Foreign() { v.counts.ForeignPeer++ }

func (v *Validator) Observe(b []byte) {
	c := &v.counts
	c.Raw++
	if len(b) != v.spec.Size {
		c.WrongLength++
		return
	}
	if !v.spec.Distinct() {
		if bytes.Equal(b, v.spec.Bytes(0)) {
			c.Valid++
		} else {
			c.Mismatch++
		}
		return
	}
	seq, ok := v.expected[sha256.Sum256(b)]
	if !ok || !bytes.Equal(b, v.spec.Bytes(seq)) {
		c.Mismatch++
		return
	}
	c.Valid++
	if v.seen[seq] {
		(*c.Duplicate)++
		return
	}
	v.seen[seq] = true
	(*c.Unique)++
	if v.haveHighest && seq < v.highest {
		(*c.Reordered)++
	}
	if !v.haveHighest || seq > v.highest {
		v.highest = seq
		v.haveHighest = true
	}
}

func (v *Validator) Result() Counts {
	c := v.counts
	if c.Unique != nil {
		missing := c.Expected - *c.Unique
		c.Missing = &missing
	}
	if c.Valid < c.Expected {
		c.CountShortfall = c.Expected - c.Valid
	}
	if c.Valid > c.Expected {
		c.Excess = c.Valid - c.Expected
	}
	return c
}

func (c Counts) Pass() bool {
	return c.Valid == c.Expected && c.WrongLength == 0 &&
		c.Mismatch == 0 && c.ForeignPeer == 0 &&
		(c.Missing == nil || *c.Missing == 0) &&
		(c.Duplicate == nil || *c.Duplicate == 0)
}
