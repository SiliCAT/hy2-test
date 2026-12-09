package transport

import (
	"bytes"
	"errors"
	"net"
	"net/netip"
	"testing"
	"time"
)

func TestUDPBoundaryAndClose(t *testing.T) {
	peer, err := net.ListenUDP("udp4", &net.UDPAddr{IP:net.IPv4(127,0,0,1)})
	if err != nil { t.Fatal(err) }
	defer peer.Close()
	u,err:=OpenUDP(netip.MustParseAddrPort("127.0.0.1:0"),peer.LocalAddr().(*net.UDPAddr).AddrPort())
	if err != nil { t.Fatal(err) }
	defer u.Close()
	deadline:=time.Now().Add(3*time.Second)
	if err=u.SetDeadline(deadline); err!=nil { t.Fatal(err) }
	if err=peer.SetDeadline(deadline); err!=nil { t.Fatal(err) }
	b:=bytes.Repeat([]byte{0x42},1514)
	if err=u.Send(b); err!=nil { t.Fatal(err) }
	buf:=make([]byte,4096)
	n,from,err:=peer.ReadFromUDPAddrPort(buf)
	if err!=nil || !bytes.Equal(buf[:n],b) { t.Fatalf("send: %d %v",n,err) }
	if _,err=peer.WriteToUDPAddrPort(b,from); err!=nil { t.Fatal(err) }
	got,err:=u.Receive()
	if err!=nil || !bytes.Equal(got,b) { t.Fatal("receive",err) }
	other,err:=net.ListenUDP("udp4",&net.UDPAddr{IP:net.IPv4(127,0,0,1)})
	if err!=nil { t.Fatal(err) }; defer other.Close()
	if _,err=other.WriteToUDPAddrPort(b,from); err!=nil { t.Fatal(err) }
	if _,err=u.Receive(); !errors.Is(err,ErrForeign) { t.Fatal("foreign",err) }
	done:=make(chan error,1)
	go func(){ _,e:=u.Receive(); done<-e }()
	if err=u.Close(); err!=nil { t.Fatal(err) }
	select {
	case e:=<-done: if !errors.Is(e,net.ErrClosed) { t.Fatal(e) }
	case <-time.After(time.Second): t.Fatal("Close did not unblock Receive")
	}
}
