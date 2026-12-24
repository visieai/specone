package greet

import "testing"

func TestHello(t *testing.T) {
	if got := Hello("ana"); got != "Hello, ana!" {
		t.Fatalf("Hello(ana) = %q", got)
	}
}
