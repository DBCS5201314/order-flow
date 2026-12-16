//go:build windows

// Windows portable folder launcher. Build with GOOS=windows GOARCH=amd64 go build -ldflags="-H windowsgui" .
package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

func main() {
	self, err := os.Executable()
	if err != nil {
		panic(err)
	}
	root := filepath.Dir(self)
	args := append([]string{filepath.Join(root, "main.py")}, os.Args[1:]...)
	cmd := exec.Command(filepath.Join(root, "runtime", "pythonw.exe"), args...)
	cmd.Dir = root
	if err = cmd.Run(); err != nil {
		title, _ := syscall.UTF16PtrFromString("Order Flow 3 Preview")
		message, _ := syscall.UTF16PtrFromString("Could not start Order Flow. Extract the entire ZIP first. Run Diagnose.cmd for details.\n" + err.Error())
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(message)), uintptr(unsafe.Pointer(title)), 16)
		os.Exit(1)
	}
}
