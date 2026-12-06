using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal static class Horizon {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr LoadLibraryEx(string file, IntPtr reserved, uint flags);

    [DllImport("kernel32.dll", CharSet = CharSet.Ansi, ExactSpelling = true)]
    private static extern IntPtr GetProcAddress(IntPtr module, string name);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl, CharSet = CharSet.Unicode)]
    private delegate int PythonMain(int argc,
        [MarshalAs(UnmanagedType.LPArray, ArraySubType = UnmanagedType.LPWStr)] string[] argv);

    [STAThread]
    private static int Main() {
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string runtime = Path.Combine(root, "runtime");
            // Resolve dependencies beside the shipped DLL or in System32.
            IntPtr dll = LoadLibraryEx(Path.Combine(runtime, "python313.dll"), IntPtr.Zero, 0x100 | 0x800);
            if (dll == IntPtr.Zero)
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            IntPtr entry = GetProcAddress(dll, "Py_Main");
            var run = (PythonMain)Marshal.GetDelegateForFunctionPointer(entry, typeof(PythonMain));
            string[] args = { Path.Combine(runtime, "pythonw.exe"), "-X", "utf8",
                              "-m", "hostrun.desktop", "--code", root };
            return run(args.Length, args);
        } catch (Exception error) {
            MessageBox.Show(error.Message, "Horizon", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
