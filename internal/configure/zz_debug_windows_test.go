package configure

import (
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/windows"
)

func TestZZDebugACL(t *testing.T) {
	home := t.TempDir()
	p := filepath.Join(home, "f")
	if err := os.WriteFile(p, []byte("{}"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, x := range []string{os.TempDir(), filepath.Dir(home), home, p} {
		sd, err := windows.GetNamedSecurityInfo(x, windows.SE_FILE_OBJECT, windows.OWNER_SECURITY_INFORMATION|windows.DACL_SECURITY_INFORMATION)
		if err != nil {
			t.Fatal(err)
		}
		println("ACL", x, sd.String())
	}
}
