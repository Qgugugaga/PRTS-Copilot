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
#include <vector>
#include <algorithm>
#include <iterator>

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

struct LinearSample { int first; int second; int fraction; };

std::vector<LinearSample> linear_grid(int source, int output) {
    std::vector<LinearSample> grid(output);
    for(int i=0;i<output;++i) {
        double center=(i+.5)*source/output-.5;
        int first=(std::max)(0,static_cast<int>(center));
        int second=(std::min)(first+1,source-1);
        grid[i]={first,second,(std::max)(0,static_cast<int>((center-first)*256+.5))};
    }
    return grid;
}

void save_bmp(fs::path const& path, D3D11_MAPPED_SUBRESOURCE const& map, int w, int h,
              int source_w=0, int source_h=0) {
    BITMAPFILEHEADER file{}; BITMAPINFOHEADER info{};
    file.bfType = 0x4D42; file.bfOffBits = sizeof(file) + sizeof(info);
    file.bfSize = file.bfOffBits + w*h*4;
    info.biSize = sizeof(info); info.biWidth = w; info.biHeight = -h;
    info.biPlanes = 1; info.biBitCount = 32; info.biCompression = BI_RGB;
    std::ofstream out(path, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.write(reinterpret_cast<char*>(&file), sizeof(file));
    out.write(reinterpret_cast<char*>(&info), sizeof(info));
    if (!source_w || (source_w==w && source_h==h)) {
        for (int y=0; y<h; ++y)
            out.write(static_cast<char*>(map.pData)+y*map.RowPitch, w*4);
        return;
    }
    auto grid_x=linear_grid(source_w,w);
    auto grid_y=linear_grid(source_h,h);
    std::vector<unsigned char> row(static_cast<size_t>(w)*4);
    for (int y=0; y<h; ++y) {
        auto ys=grid_y[y];
        auto above=static_cast<unsigned char const*>(map.pData)+ys.first*map.RowPitch;
        auto below=static_cast<unsigned char const*>(map.pData)+ys.second*map.RowPitch;
        for (int x=0; x<w; ++x) {
            auto xs=grid_x[x];
            for(int c=0;c<4;++c) {
                int left=xs.first*4+c, right=xs.second*4+c;
                int top=above[left]*(256-xs.fraction)+above[right]*xs.fraction;
                int bottom=below[left]*(256-xs.fraction)+below[right]*xs.fraction;
                row[x*4+c]=static_cast<unsigned char>((top*(256-ys.fraction)+bottom*ys.fraction+32768)>>16);
            }
        }
        out.write(reinterpret_cast<char const*>(row.data()),w*4);
    }
}

constexpr uint64_t MiB=1024ULL*1024;
constexpr uint64_t sequence_byte_cap=256*MiB;
constexpr int sequence_frame_cap=120;
constexpr int64_t sequence_interval_ns=50000000;

void check_memory_budget() {
    MEMORYSTATUSEX memory{};
    memory.dwLength=sizeof(memory);
    if(!GlobalMemoryStatusEx(&memory) || memory.ullAvailPhys < 1024*MiB)
        throw std::runtime_error("Available system memory below 1GiB, sequence stopped");
}

void restrict_capture_cpu() {
    auto process=GetCurrentProcess();
    DWORD_PTR allowed_mask=0, system_mask=0, limit=0;
    if(!GetProcessAffinityMask(process,&allowed_mask,&system_mask))
        throw std::runtime_error("Cannot read capture process CPU affinity");
    for(int i=0; i<2 && allowed_mask; ++i) {
        DWORD_PTR bit=allowed_mask & (~allowed_mask+1);
        limit|=bit; allowed_mask&=~bit;
    }
    if(!limit || !SetProcessAffinityMask(process,limit) || !SetPriorityClass(process,BELOW_NORMAL_PRIORITY_CLASS))
        throw std::runtime_error("Could not limit capture CPUs and set low priority");
}

void validate_sequence_path(fs::path const& out) {
    auto private_root=fs::weakly_canonical(L"D:\\PRTS-Copilot\\private\\i0");
    auto sequence_root=private_root/L"replay-round3";
    if(fs::is_symlink(sequence_root) || fs::weakly_canonical(out.parent_path()) != sequence_root)
        throw std::runtime_error("Sequence output must be a new child of private/i0/replay-round3");
    uint64_t used=0;
    for(auto const& item: fs::recursive_directory_iterator(private_root)) {
        if(item.is_regular_file() && !item.is_symlink()) used+=item.file_size();
        if(used>2048*MiB-sequence_byte_cap-2*MiB) throw std::runtime_error("Private I0 recording budget unavailable");
    }
    std::wstring slot=out.filename().wstring();
    if(slot!=L"seq-04" && slot!=L"seq-05")
        throw std::runtime_error("CAP-I0-004 allows only the two new named sequence slots");
    uint64_t previously_recorded=0;
    for(auto const* name : {L"seq-04",L"seq-05"}) {
        auto part=sequence_root/name;
        if(fs::is_symlink(part)) throw std::runtime_error("Invalid CAP-I0-004 sequence location");
        if(fs::is_directory(part))
            for(auto const& file: fs::directory_iterator(part))
                if(file.is_regular_file()) previously_recorded+=file.file_size();
    }
    if(previously_recorded>sequence_byte_cap || fs::space(private_root).available<sequence_byte_cap+2*MiB)
        throw std::runtime_error("CAP-I0-004 budget or free space unavailable");
}

std::pair<int,int> sequence_dimensions(int width, int height) {
    double scale=(std::min)(1.,(std::min)(960./width,540./height));
    return {(std::max)(1,static_cast<int>(width*scale)),(std::max)(1,static_cast<int>(height*scale))};
}

int resample_check(fs::path const& input, fs::path const& output) {
    auto root=fs::canonical(L"D:\\PRTS-Copilot\\private\\i0");
    auto source=fs::canonical(input);
    auto relative=fs::relative(source,root);
    if(relative.empty() || relative.is_absolute() || *relative.begin()==L".." ||
       fs::canonical(output.parent_path())!=root/L"operator-round3" || fs::exists(output))
        throw std::runtime_error("Offline resample check requires local private input and new operator-round3 output");
    check_memory_budget();
    restrict_capture_cpu();
    std::ifstream stream(source,std::ios::binary);
    stream.exceptions(std::ios::failbit|std::ios::badbit);
    BITMAPFILEHEADER file{}; BITMAPINFOHEADER info{};
    stream.read(reinterpret_cast<char*>(&file),sizeof(file));
    stream.read(reinterpret_cast<char*>(&info),sizeof(info));
    if(file.bfType!=0x4D42 || file.bfOffBits!=54 || info.biSize!=40 || info.biBitCount!=32 ||
       info.biCompression!=BI_RGB || info.biWidth<=0 || info.biWidth>4096 || info.biHeight>=0 || info.biHeight < -4096)
        throw std::runtime_error("Offline resample requires top-down 32-bit WGC BMP");
    int source_w=info.biWidth, source_h=-info.biHeight;
    std::vector<char> pixels(static_cast<size_t>(source_w)*source_h*4);
    stream.read(pixels.data(),pixels.size());
    D3D11_MAPPED_SUBRESOURCE view{};
    view.pData=pixels.data(); view.RowPitch=static_cast<UINT>(source_w*4);
    auto [w,h]=sequence_dimensions(source_w,source_h);
    save_bmp(output,view,w,h,source_w,source_h);
    std::cout << "offline_resample=bilinear width=" << w << " height=" << h << '\n';
    return 0;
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
        if (argc == 4 && std::wstring(argv[1]) == L"resample-check") return resample_check(argv[2],argv[3]);
        bool record_sequence=argc==5 && std::wstring(argv[1])==L"capture-sequence";
        if (argc != 5 || (!record_sequence && std::wstring(argv[1]) != L"capture")) {
            std::cerr << "Usage: capture.exe list-sources | capture HWND SECONDS NEW_OUTPUT_DIR | capture-sequence HWND SECONDS NEW_PRIVATE_DIR\n";
            return 2;
        }
        size_t used=0;
        auto handle=std::stoull(argv[2], &used);
        if(used != std::wstring(argv[2]).size()) throw std::runtime_error("Invalid HWND");
        HWND hwnd=reinterpret_cast<HWND>(static_cast<uintptr_t>(handle));
        double seconds=std::stod(argv[3], &used);
        if(used != std::wstring(argv[3]).size() || !(seconds>=1 && seconds<=(record_sequence?6:15)))
            throw std::runtime_error("Duration outside probe bounds (sequence: 1..6 seconds; still: 1..15)");
        if(!IsWindow(hwnd) || !allowed(hwnd) || !IsWindowVisible(hwnd) || IsIconic(hwnd))
            throw std::runtime_error("Selected emulator window unavailable, hidden or minimized");
        fs::path out=fs::absolute(argv[4]);
        if(out.root_name() != L"D:") throw std::runtime_error("Output must be on D:");
        if(fs::exists(out)) throw std::runtime_error("Output directory must be new");
        if(record_sequence) {
            validate_sequence_path(out);
            check_memory_budget();
            restrict_capture_cpu();
        }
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
        std::ofstream sequence;
        int store_w=size.Width, store_h=size.Height;
        if(record_sequence) {
            auto dimensions=sequence_dimensions(size.Width,size.Height);
            store_w=dimensions.first; store_h=dimensions.second;
            sequence.exceptions(std::ios::failbit|std::ios::badbit);
            sequence.open(out/L"sequence.csv");
            sequence << "frame_id,monotonic_ns,wgc_100ns,width,height,source_width,source_height,path\n";
        }
        std::ofstream csv(out/L"frames.csv"); csv.exceptions(std::ios::failbit|std::ios::badbit);
        csv << "frame_id,monotonic_ns,wgc_100ns,width,height,hash_fnv1a,black_pixels,readback_ms\n";
        auto epoch=monotonic_ns();
        std::ofstream meta(out/L"metadata.json"); meta.exceptions(std::ios::failbit|std::ios::badbit);
        meta << "{\"schema_version\":1,\"source\":\"WGC\",\"capture_epoch\":" << epoch
             << ",\"hwnd\":" << handle << ",\"view_id\":\"user-selected\",\"content_rect\":[0,0,"
             << size.Width << ',' << size.Height << "],\"validity\":\"Uncalibrated\",\"roi\":\"full-window\"";
        if(record_sequence) meta << ",\"sequence_format\":\"i0-bmp-v1\",\"resample\":\"bilinear\",\"nominal_interval_ns\":" << sequence_interval_ns;
        meta << "}";
        meta.close();
        guard.session.StartCapture();
        int count=0, saved=0; int64_t last_saved=0;
        uint64_t saved_bytes=0;
        uint64_t bmp_bytes=54ULL+static_cast<uint64_t>(store_w)*store_h*4;
        com_ptr<ID3D11Texture2D> staging;
        auto deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(static_cast<int>(seconds*1000));
        while(!stopped && std::chrono::steady_clock::now()<deadline) {
            if(record_sequence && (saved>=sequence_frame_cap || saved_bytes+bmp_bytes>sequence_byte_cap)) break;
            if(!IsWindow(hwnd) || IsIconic(hwnd) || (record_sequence && !IsWindowVisible(hwnd)))
                throw std::runtime_error("Window lost/minimized/hidden");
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
                if(record_sequence) {
                    if(!last_saved || stamp-last_saved>=sequence_interval_ns) {
                        check_memory_budget();
                        std::string name="frame-"+std::to_string(count+1)+".bmp";
                        save_bmp(out/name,mapped,store_w,store_h,size.Width,size.Height);
                        sequence << count+1 << ',' << stamp << ',' << frame.SystemRelativeTime().count() << ',' << store_w << ','
                                 << store_h << ',' << size.Width << ',' << size.Height << ',' << name << '\n';
                        sequence.flush(); // Publish the index only after the complete BMP has closed.
                        ++saved; saved_bytes+=bmp_bytes; last_saved=stamp;
                    }
                } else if(count==0) save_bmp(out/L"first.bmp",mapped,size.Width,size.Height);
            } catch(...) { context->Unmap(staging.get(),0); throw; }
            context->Unmap(staging.get(),0);
            csv << ++count << ',' << stamp << ',' << frame.SystemRelativeTime().count() << ','
                << size.Width << ',' << size.Height << ',' << hash << ',' << black << ','
                << (monotonic_ns()-stamp)/1e6 << '\n';
            frame.Close();
        }
        std::cout << "frames=" << count << " elapsed_ms=" << (monotonic_ns()-epoch)/1e6
                  << " stopped=" << stopped << " output_local_only=1\n";
        if(record_sequence) std::cout << "saved_frames=" << saved << " saved_bytes=" << saved_bytes << '\n';
        if(record_sequence) {
            FILETIME created{}, exited{}, kernel{}, user{};
            if(GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user)) {
                ULARGE_INTEGER a{}, b{};
                a.LowPart=kernel.dwLowDateTime; a.HighPart=kernel.dwHighDateTime;
                b.LowPart=user.dwLowDateTime; b.HighPart=user.dwHighDateTime;
                std::cout << "capture_cpu_100ns=" << a.QuadPart+b.QuadPart << '\n';
            }
        }
        return count>0 && (!record_sequence || saved>0) ? 0 : 3;
    } catch(hresult_error const& e) {
        std::cerr << "WGC HRESULT=0x" << std::hex << static_cast<uint32_t>(e.code()) << '\n'; return 1;
    } catch(std::exception const& e) { std::cerr << e.what() << '\n'; return 1; }
}
