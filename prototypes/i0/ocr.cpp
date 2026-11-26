// Local Windows OCR probe; no network, capture or game control.
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.Storage.Streams.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Media.Ocr.h>
#include <chrono>
#include <iostream>
#include <string>
using namespace winrt;
using namespace winrt::Windows;
std::string quote(hstring const& text) {
    std::string result="\"";
    for(unsigned char c : to_string(text)) {
        if(c=='"' || c=='\\') { result+='\\'; result+=c; }
        else if(c<32) { const char* hex="0123456789abcdef"; result+="\\u00"; result+=hex[c>>4]; result+=hex[c&15]; }
        else result+=c;
    }
    return result+'"';
}
int wmain(int argc, wchar_t** argv) {
    try {
        init_apartment(apartment_type::multi_threaded);
        using Media::Ocr::OcrEngine;
        if(argc==2 && std::wstring(argv[1])==L"languages") {
            std::cout << "{\"max_dimension\":" << OcrEngine::MaxImageDimension() << ",\"languages\":[";
            bool first=true;
            for(auto language:OcrEngine::AvailableRecognizerLanguages()) {
                if(!first) std::cout << ','; first=false;
                std::cout << quote(language.LanguageTag());
            }
            std::cout << "]}\n"; return 0;
        }
        if(argc!=3) { std::cerr << "Usage: ocr.exe languages | ABSOLUTE_IMAGE_PATH LANGUAGE\n"; return 2; }
        auto engine=OcrEngine::TryCreateFromLanguage(Globalization::Language(argv[2]));
        if(!engine) { std::cerr << "Requested OCR language unavailable\n"; return 3; }
        auto file=Storage::StorageFile::GetFileFromPathAsync(argv[1]).get();
        auto stream=file.OpenAsync(Storage::FileAccessMode::Read).get();
        auto decoder=Graphics::Imaging::BitmapDecoder::CreateAsync(stream).get();
        if(decoder.PixelWidth()>OcrEngine::MaxImageDimension() || decoder.PixelHeight()>OcrEngine::MaxImageDimension())
            throw std::runtime_error("Image exceeds OCR dimension; resize locally first");
        auto bitmap=decoder.GetSoftwareBitmapAsync(Graphics::Imaging::BitmapPixelFormat::Bgra8,
            Graphics::Imaging::BitmapAlphaMode::Ignore).get();
        auto begin=std::chrono::steady_clock::now();
        auto result=engine.RecognizeAsync(bitmap).get();
        auto elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        std::cout << "{\"schema_version\":1,\"language\":" << quote(engine.RecognizerLanguage().LanguageTag())
                  << ",\"recognize_ms\":" << elapsed << ",\"confidence\":null,\"lines\":[";
        bool first=true;
        for(auto line:result.Lines()) {
            if(!first) std::cout << ','; first=false;
            std::cout << "{\"text\":" << quote(line.Text()) << ",\"words\":[";
            bool wordFirst=true;
            for(auto word:line.Words()) {
                if(!wordFirst) std::cout << ','; wordFirst=false;
                auto box=word.BoundingRect();
                std::cout << "{\"text\":" << quote(word.Text()) << ",\"box\":[" << box.X << ',' << box.Y << ',' << box.Width << ',' << box.Height << "]}";
            }
            std::cout << "]}";
        }
        std::cout << "]}\n";
        bitmap.Close(); stream.Close(); return 0;
    } catch(hresult_error const& error) {
        std::cerr << "OCR HRESULT=0x" << std::hex << static_cast<uint32_t>(error.code()) << '\n'; return 1;
    } catch(std::exception const& error) { std::cerr << error.what() << '\n'; return 1; }
}
