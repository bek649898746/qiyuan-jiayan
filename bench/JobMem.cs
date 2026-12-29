using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class JobMem
{
    [StructLayout(LayoutKind.Sequential)]
    public struct IO_COUNTERS { public ulong a,b,c,d,e,f; }

    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_BASIC_LIMIT_INFORMATION
    {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize;
        public UIntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION Basic;
        public IO_COUNTERS IoInfo;
        public UIntPtr ProcessMemoryLimit;
        public UIntPtr JobMemoryLimit;
        public UIntPtr PeakProcessMemoryUsed;
        public UIntPtr PeakJobMemoryUsed;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateJobObject(IntPtr attr, string name);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr proc);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool QueryInformationJobObject(IntPtr job, int cls, out JOBOBJECT_EXTENDED_LIMIT_INFORMATION info, int len, IntPtr ret);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr h);

    public static string LastOutput = "";

    // 返回: [ms, peakJobMB, peakProcMB, exitCode, outLen, jobQueryOk]
    public static double[] Measure(string exe, string args, string wd)
    {
        IntPtr job = CreateJobObject(IntPtr.Zero, null);
        var psi = new ProcessStartInfo();
        psi.FileName = exe;
        psi.Arguments = args;
        psi.WorkingDirectory = wd;
        psi.UseShellExecute = false;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.CreateNoWindow = true;
        var p = new Process();
        p.StartInfo = psi;
        var sw = Stopwatch.StartNew();
        p.Start();
        AssignProcessToJobObject(job, p.Handle);
        var ot = p.StandardOutput.ReadToEndAsync();
        var et = p.StandardError.ReadToEndAsync();
        p.WaitForExit();
        sw.Stop();
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info;
        bool ok = QueryInformationJobObject(job, 9, out info, Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION)), IntPtr.Zero);
        long peakJob = 0, peakProc = 0;
        if (ok) { peakJob = (long)info.PeakJobMemoryUsed; peakProc = (long)info.PeakProcessMemoryUsed; }
        int rc = p.ExitCode;
        string so = ot.Result;
        LastOutput = so == null ? "" : so.Trim();
        p.Dispose();
        CloseHandle(job);
        double[] res = new double[6];
        res[0] = sw.Elapsed.TotalMilliseconds;
        res[1] = peakJob / 1048576.0;
        res[2] = peakProc / 1048576.0;
        res[3] = rc;
        res[4] = LastOutput.Length;
        res[5] = ok ? 1 : 0;
        return res;
    }
}