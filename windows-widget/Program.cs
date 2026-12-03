using System.Runtime.InteropServices;
using Microsoft.Windows.Widgets.Providers;
using WinRT;

internal static class Program
{
    private static readonly Guid ProviderId = new("d5f2d60c-f4c5-43fe-a62a-67497de2daca");
    private static readonly WidgetFactory Factory = new();

    [MTAThread]
    private static void Main(string[] args)
    {
        if (args.Length == 0)
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(
                "ms-settings:lockscreen") { UseShellExecute = true });
            return;
        }

        ComWrappersSupport.InitializeComWrappers();
        Marshal.ThrowExceptionForHR(CoRegisterClassObject(in ProviderId, Factory, 4, 1, out _));
        Thread.Sleep(Timeout.Infinite);
    }

    [DllImport("ole32.dll")]
    private static extern int CoRegisterClassObject(in Guid id,
        [MarshalAs(UnmanagedType.IUnknown)] object factory, uint context, uint flags, out uint cookie);
}

[ComImport, Guid("00000001-0000-0000-C000-000000000046")]
[InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
internal interface IClassFactory
{
    [PreserveSig]
    int CreateInstance(IntPtr outer, in Guid id, out IntPtr instance);

    [PreserveSig]
    int LockServer([MarshalAs(UnmanagedType.Bool)] bool locked);
}

[ComVisible(true)]
internal sealed class WidgetFactory : IClassFactory
{
    private readonly Lazy<WidgetProvider> provider = new(() => new WidgetProvider());

    public int CreateInstance(IntPtr outer, in Guid id, out IntPtr instance)
    {
        instance = IntPtr.Zero;
        if (outer != IntPtr.Zero)
            return unchecked((int)0x80040110); // CLASS_E_NOAGGREGATION

        IntPtr inspectable = IntPtr.Zero;
        try
        {
            inspectable = MarshalInspectable<IWidgetProvider>.FromManaged(provider.Value);
            return Marshal.QueryInterface(inspectable, in id, out instance);
        }
        catch (Exception exception)
        {
            return Marshal.GetHRForException(exception);
        }
        finally
        {
            if (inspectable != IntPtr.Zero)
                Marshal.Release(inspectable);
        }
    }

    public int LockServer(bool locked) => 0;
}
