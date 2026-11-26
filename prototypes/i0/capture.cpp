// I0 read-only WGC probe. No game input, process-memory access or networking.
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <atomic>

// Public Microsoft IGraphicsCaptureItemInterop ABI, absent from SDK 17763.
struct __declspec(uuid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356")) CaptureInterop : IUnknown {
    virtual HRESULT __stdcall CreateForWindow(HWND, REFIID, void**) = 0;
    virtual HRESULT __stdcall CreateForMonitor(HMONITOR, REFIID, void**) = 0;
};
using namespace winrt;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
namespace fs = std::filesystem;
std::atomic<bool> stopped{false};
BOOL WINAPI stop_handler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT) { stopped = true; return TRUE; }
    return FALSE;
}
bool allowed(HWND hwnd) {
    wchar_t title[512]{};
    GetWindowTextW(hwnd, title, 512);
    std::wstring text(title);
    return text.find(L"雷电") != std::wstring::npos || text.find(L"LDPlayer") != std::wstring::npos;
}
BOOL CALLBACK enumerate(HWND hwnd, LPARAM) {
    if (allowed(hwnd)) {
        RECT rect{}; GetWindowRect(hwnd, &rect);
        std::cout << "hwnd=" << reinterpret_cast<uintptr_t>(hwnd)
                  << " visible=" << IsWindowVisible(hwnd) << " minimized=" << IsIconic(hwnd)
                  << " width=" << rect.right-rect.left << " height=" << rect.bottom-rect.top << '\n';
    }
    return TRUE;
}
int64_t monotonic_ns() {
    LARGE_INTEGER ticks{}, freq{};
    QueryPerformanceCounter(&ticks); QueryPerformanceFrequency(&freq);
    return (ticks.QuadPart / freq.QuadPart) * 1000000000LL
        + (ticks.QuadPart % freq.QuadPart) * 1000000000LL / freq.QuadPart;
}
void save_bmp(fs::path const& path, D3D11_MAPPED_SUBRESOURCE const& map, int w, int h) {
    BITMAPFILEHEADER file{}; BITMAPINFOHEADER info{};
    file.bfType = 0x4D42; file.bfOffBits = sizeof(file) + sizeof(info);
    file.bfSize = file.bfOffBits + w*h*4;
    info.biSize = sizeof(info); info.biWidth = w; info.biHeight = -h;
    info.biPlanes = 1; info.biBitCount = 32; info.biCompression = BI_RGB;
    std::ofstream out(path, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.write(reinterpret_cast<char*>(&file), sizeof(file));
    out.write(reinterpret_cast<char*>(&info), sizeof(info));
    for (int y=0; y<h; ++y)
        out.write(static_cast<char*>(map.pData)+y*map.RowPitch, w*4);
}
struct SessionGuard {
    GraphicsCaptureSession session{nullptr};
    Direct3D11CaptureFramePool pool{nullptr};
    ~SessionGuard() { try { if(session) session.Close(); if(pool) pool.Close(); } catch(...) {} }
};
int wmain(int argc, wchar_t** argv) {
    try {
        SetConsoleCtrlHandler(stop_handler, TRUE);
        if (argc == 2 && std::wstring(argv[1]) == L"list-sources") {
            EnumWindows(enumerate, 0); return 0;
        }
        if (argc != 5 || std::wstring(argv[1]) != L"capture") {
            std::cerr << "Usage: capture.exe list-sources | capture HWND SECONDS NEW_OUTPUT_DIR\n";
            return 2;
        }
        size_t used=0;
        auto handle=std::stoull(argv[2], &used);
        if(used != std::wstring(argv[2]).size()) throw std::runtime_error("Invalid HWND");
        HWND hwnd=reinterpret_cast<HWND>(static_cast<uintptr_t>(handle));
        double seconds=std::stod(argv[3], &used);
        if(used != std::wstring(argv[3]).size() || !(seconds>=1 && seconds<=15))
            throw std::runtime_error("Duration must be 1..15 seconds");
        if(!IsWindow(hwnd) || !allowed(hwnd) || !IsWindowVisible(hwnd) || IsIconic(hwnd))
            throw std::runtime_error("Selected emulator window unavailable, hidden or minimized");
        fs::path out=fs::absolute(argv[4]);
        if(out.root_name() != L"D:") throw std::runtime_error("Output must be on D:");
        if(fs::exists(out)) throw std::runtime_error("Output directory must be new");
        init_apartment(apartment_type::multi_threaded);
        if(!GraphicsCaptureSession::IsSupported()) throw std::runtime_error("WGC not supported");
        auto factory=get_activation_factory<GraphicsCaptureItem, CaptureInterop>();
        GraphicsCaptureItem item{nullptr};
        check_hresult(factory->CreateForWindow(hwnd, guid_of<GraphicsCaptureItem>(), put_abi(item)));
        auto size=item.Size();
        if(size.Width<=0 || size.Height<=0 || size.Width>4096 || size.Height>4096)
            throw std::runtime_error("Window dimensions exceed probe budget");
        com_ptr<ID3D11Device> device; com_ptr<ID3D11DeviceContext> context;
        check_hresult(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,nullptr,0,D3D11_SDK_VERSION,device.put(),nullptr,context.put()));
        auto dxgi=device.as<IDXGIDevice>();
        winrt::Windows::Foundation::IInspectable inspectable;
        check_hresult(CreateDirect3D11DeviceFromDXGIDevice(dxgi.get(),reinterpret_cast<::IInspectable**>(put_abi(inspectable))));
        auto rtDevice=inspectable.as<IDirect3DDevice>();
        SessionGuard guard;
        guard.pool=Direct3D11CaptureFramePool::CreateFreeThreaded(rtDevice,
            DirectXPixelFormat::B8G8R8A8UIntNormalized,2,size);
        guard.session=guard.pool.CreateCaptureSession(item);
        fs::create_directories(out);
        std::ofstream csv(out/L"frames.csv"); csv.exceptions(std::ios::failbit|std::ios::badbit);
        csv << "frame_id,monotonic_ns,wgc_100ns,width,height,hash_fnv1a,black_pixels,readback_ms\n";
        auto epoch=monotonic_ns();
        std::ofstream meta(out/L"metadata.json"); meta.exceptions(std::ios::failbit|std::ios::badbit);
        meta << "{\"schema_version\":1,\"source\":\"WGC\",\"capture_epoch\":" << epoch
             << ",\"hwnd\":" << handle << ",\"view_id\":\"user-selected\",\"content_rect\":[0,0,"
             << size.Width << ',' << size.Height << "],\"validity\":\"Uncalibrated\",\"roi\":\"full-window\"}";
        meta.close();
        guard.session.StartCapture();
        int count=0; com_ptr<ID3D11Texture2D> staging;
        auto deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(static_cast<int>(seconds*1000));
        while(!stopped && std::chrono::steady_clock::now()<deadline) {
            if(!IsWindow(hwnd) || IsIconic(hwnd)) throw std::runtime_error("Window lost/minimized");
            auto frame=guard.pool.TryGetNextFrame();
            if(!frame) { Sleep(2); continue; }
            auto stamp=monotonic_ns(); auto actual=frame.ContentSize();
            if(actual.Width!=size.Width || actual.Height!=size.Height)
                throw std::runtime_error("Window resized; restart capture with a new epoch");
            auto access=frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
            com_ptr<ID3D11Texture2D> texture;
            check_hresult(access->GetInterface(__uuidof(ID3D11Texture2D),texture.put_void()));
            if(!staging) {
                D3D11_TEXTURE2D_DESC desc{}; texture->GetDesc(&desc);
                desc.Usage=D3D11_USAGE_STAGING; desc.BindFlags=0; desc.MiscFlags=0;
                desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
                check_hresult(device->CreateTexture2D(&desc,nullptr,staging.put()));
            }
            context->CopyResource(staging.get(),texture.get());
            D3D11_MAPPED_SUBRESOURCE mapped{};
            check_hresult(context->Map(staging.get(),0,D3D11_MAP_READ,0,&mapped));
            uint64_t hash=14695981039346656037ULL; uint64_t black=0;
            try {
                for(int y=0; y<size.Height; ++y) {
                    auto row=static_cast<unsigned char*>(mapped.pData)+y*mapped.RowPitch;
                    for(int x=0; x<size.Width; ++x) {
                        auto p=row+x*4; if(p[0]<4 && p[1]<4 && p[2]<4) ++black;
                        for(int c=0; c<3; ++c) { hash ^= p[c]; hash *= 1099511628211ULL; }
                    }
                }
                if(count==0) save_bmp(out/L"first.bmp",mapped,size.Width,size.Height);
            } catch(...) { context->Unmap(staging.get(),0); throw; }
            context->Unmap(staging.get(),0);
            csv << ++count << ',' << stamp << ',' << frame.SystemRelativeTime().count() << ','
                << size.Width << ',' << size.Height << ',' << hash << ',' << black << ','
                << (monotonic_ns()-stamp)/1e6 << '\n';
            frame.Close();
        }
        std::cout << "frames=" << count << " elapsed_ms=" << (monotonic_ns()-epoch)/1e6
                  << " stopped=" << stopped << " output_local_only=1\n";
        return count>0 ? 0 : 3;
    } catch(hresult_error const& e) {
        std::cerr << "WGC HRESULT=0x" << std::hex << static_cast<uint32_t>(e.code()) << '\n'; return 1;
    } catch(std::exception const& e) { std::cerr << e.what() << '\n'; return 1; }
}
