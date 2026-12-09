// dtq is the deliberately small A00 functional reference, not a benchmark.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/netip"
	"os"
	"time"

	"github.com/SiliCAT/hy2-test/internal/frame"
	"github.com/SiliCAT/hy2-test/internal/transport"
	"github.com/SiliCAT/hy2-test/internal/validate"
)

type SendResult struct {
	Attempted int `json:"attempted"`
	OK int `json:"api_ok"`
	Errors int `json:"api_error"`
	Error string `json:"error,omitempty"`
}

type Report struct {
	Schema string `json:"schema_version"`
	Run string `json:"run_id"`
	Environment string `json:"environment_id"`
	Group string `json:"group_id"`
	Mode string `json:"mode"`
	Bind string `json:"bind"`
	Peer string `json:"peer"`
	Pattern string `json:"pattern"`
	Size int `json:"payload_bytes"`
	Count int `json:"count_per_direction"`
	PPS int `json:"rate_pps"`
	TxSeed uint64 `json:"tx_seed"`
	RxSeed uint64 `json:"rx_seed"`
	Timeout string `json:"timeout"`
	StartDelay string `json:"start_delay"`
	Started string `json:"started_utc"`
	Ended string `json:"ended_utc"`
	Send *SendResult `json:"send"`
	Recv *validate.Counts `json:"recv"`
	ReceiveError string `json:"receive_error,omitempty"`
	Status string `json:"status"`
}

func receive(t transport.Transport, v *validate.Validator) string {
	for {
		b, err := t.Receive()
		if errors.Is(err, transport.ErrForeign) {
			v.Foreign()
			continue
		}
		if err != nil {
			var ne net.Error
			if errors.As(err, &ne) && ne.Timeout() {
				return "" // finite receive window, not an asserted delivery
			}
			return err.Error()
		}
		v.Observe(b)
	}
}

func send(t transport.Transport, spec frame.Spec, count, pps int, delay time.Duration, deadline time.Time) SendResult {
	r := SendResult{}
	wait := func(d time.Duration) bool {
		if !time.Now().Add(d).Before(deadline) {
			return false
		}
		time.Sleep(d)
		return time.Now().Before(deadline)
	}
	if !wait(delay) {
		r.Error = "deadline before sending"
		return r
	}
	interval := time.Second / time.Duration(pps)
	for i := 0; i < count; i++ {
		if i > 0 && !wait(interval) {
			r.Error = "deadline before completing send"
			break
		}
		r.Attempted++
		if err := t.Send(spec.Bytes(uint64(i))); err != nil {
			r.Errors++
			r.Error = err.Error()
			break
		}
		r.OK++
	}
	return r
}

func run() error {
	mode := flag.String("mode", "duplex", "send, recv or duplex")
	bindStr := flag.String("bind", "", "local IPv4:port")
	peerStr := flag.String("peer", "", "expected peer IPv4:port")
	pattern := flag.String("pattern", "frame", "random, zero, fixed, frame or vlan")
	size := flag.Int("size", 1514, "exact datagram bytes (no extra header)")
	count := flag.Int("count", 1000, "datagrams per active direction")
	pps := flag.Int("pps", 100, "nominal send pacing")
	txSeed := flag.Uint64("tx-seed", 1, "outgoing generator seed")
	rxSeed := flag.Uint64("rx-seed", 1, "expected incoming seed")
	timeout := flag.Duration("timeout", 15*time.Second, "whole run window")
	delay := flag.Duration("start-delay", time.Second, "delay before sending")
	runID := flag.String("run-id", "manual", "experiment run identifier")
	env := flag.String("env", "E01", "experiment environment identifier")
	flag.Parse()
	if flag.NArg() != 0 || (*mode != "send" && *mode != "recv" && *mode != "duplex") ||
		*count <= 0 || *pps <= 0 || *pps > int(time.Second) || *timeout <= 0 || *delay < 0 || *delay >= *timeout {
		return fmt.Errorf("invalid mode/count/pps/timeout/start-delay or positional arguments")
	}
	bind, err := netip.ParseAddrPort(*bindStr)
	if err != nil || bind.Port() == 0 {
		return fmt.Errorf("invalid bind IPv4:port")
	}
	peer, err := netip.ParseAddrPort(*peerStr)
	if err != nil || peer.Port() == 0 || peer == bind {
		return fmt.Errorf("invalid peer IPv4:port")
	}
	tx := frame.Spec{Pattern: *pattern, Size: *size, Seed: *txSeed}
	rx := frame.Spec{Pattern: *pattern, Size: *size, Seed: *rxSeed}
	if err := tx.Validate(); err != nil {
		return err
	}
	var validator *validate.Validator
	if *mode != "send" {
		validator, err = validate.New(rx, *count)
		if err != nil {
			return err
		}
	}
	u, err := transport.OpenUDP(bind, peer)
	if err != nil {
		return err
	}
	defer u.Close()
	now := time.Now()
	deadline := now.Add(*timeout)
	if err := u.SetDeadline(deadline); err != nil {
		return err
	}
	r := Report{Schema: "dtq-a00-v1", Run: *runID, Environment: *env, Group: "A00",
		Mode: *mode, Bind: bind.String(), Peer: peer.String(), Pattern: *pattern,
		Size: *size, Count: *count, PPS: *pps, TxSeed: *txSeed, RxSeed: *rxSeed,
		Timeout: timeout.String(), StartDelay: delay.String(), Started: now.UTC().Format(time.RFC3339Nano),
		Status: "PASS"}
	fmt.Fprintln(os.Stderr, "READY", bind)
	var done chan string
	if validator != nil {
		done = make(chan string, 1)
		go func() { done <- receive(u, validator) }()
	}
	if *mode != "recv" {
		result := send(u, tx, *count, *pps, *delay, deadline)
		r.Send = &result
		if result.OK != *count || result.Error != "" {
			r.Status = "FAIL"
		}
	}
	if done != nil {
		r.ReceiveError = <-done
		result := validator.Result()
		r.Recv = &result
		if r.ReceiveError != "" || !result.Pass() {
			r.Status = "FAIL"
		}
	}
	r.Ended = time.Now().UTC().Format(time.RFC3339Nano)
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(r); err != nil {
		return err
	}
	if r.Status != "PASS" {
		return fmt.Errorf("functional check failed")
	}
	return nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
