// RETSAR RDS listener harness (laboratory). Loads the real RETSAR-RdsBridge.dll,
// obtains IRetsarRdsLabControl through the in-process COM factory, wraps it in
// LabBridgeSeatPort -> WindowsBridgeSeatExecutor -> SeatLifecycleEngine, and reports
// the connected stack's honest state.
//
// This connects the new executor/mapping layers against the real bridge binary (COM
// symbols and CLSID), not a source fake. It does NOT start an experiment or open a
// session: it validates only the layer wiring, and that the SeatLifecycleEngine
// capability gate is closed before any provider/control call (so no StartListen or
// protocol mock is required here). TermService, session creation and device assignment
// are never touched.
//
// Usage: RETSAR-rds-bridge-harness.exe <path-to-RETSAR-RdsBridge.dll>
#include "../rds/lab_bridge_seat_port.hpp"
#include "../rds/windows_bridge_executor.hpp"
#include "../rds/native_rds_bridge.hpp"
#include "../lifecycle.hpp"
#include "../journal.hpp"
#include <objbase.h>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <memory>

namespace {
using namespace seats::rds;
using namespace seats::runtime;
unsigned passed=0,failed=0;
void check(bool ok,const char* msg){if(ok)++passed;else++failed;std::cout<<(ok?"PASS ":"FAIL ")<<msg<<'\n';std::cout.flush();}
using GetClassObject=HRESULT(STDAPICALLTYPE*)(REFCLSID,REFIID,LPVOID*);
template<class T> T symbol(HMODULE m,const char* name){auto a=GetProcAddress(m,name);T r=nullptr;static_assert(sizeof(r)==sizeof(a));std::memcpy(&r,&a,sizeof(r));if(!r)throw std::runtime_error(std::string("missing export: ")+name);return r;}
template<class I> struct Ref{I* v=nullptr;Ref()=default;explicit Ref(I* p):v(p){}~Ref(){if(v)v->Release();}I* get()const{return v;}I** put(){return &v;}I* operator->()const{return v;}explicit operator bool()const{return v!=nullptr;}};
}

int wmain(int argc,wchar_t** argv){
    using namespace seats::runtime;
    if(argc<2){std::cerr<<"usage: harness.exe <RdsBridge.dll>\n";return 2;}
    const std::filesystem::path dll=argv[1];
    if(!std::filesystem::exists(dll)){std::cerr<<"bridge dll not found: "<<dll<<"\n";return 3;}
    HMODULE mod=LoadLibraryW(dll.c_str());
    if(!mod){std::cerr<<"LoadLibrary failed: "<<GetLastError()<<"\n";return 4;}
    auto getFactory=symbol<GetClassObject>(mod,"DllGetClassObject");
    if(FAILED(CoInitializeEx(nullptr,COINIT_MULTITHREADED))){std::cerr<<"MTA init failed\n";return 5;}

    Ref<IClassFactory> factory;
    if(FAILED(getFactory(NativeRdsBridgeClass,__uuidof(IClassFactory),reinterpret_cast<void**>(factory.put())))){std::cerr<<"factory create failed\n";CoUninitialize();return 6;}
    Ref<IWRdsProtocolManager> manager;
    if(FAILED(factory->CreateInstance(nullptr,__uuidof(IWRdsProtocolManager),reinterpret_cast<void**>(manager.put())))){std::cerr<<"manager create failed\n";CoUninitialize();return 7;}
    Ref<IWRdsProtocolListener> listener;
    wchar_t name[]=L"RETSAR-Lab-Harness";
    if(FAILED(manager->CreateListener(name,listener.put()))){std::cerr<<"listener create failed\n";CoUninitialize();return 8;}
    Ref<IRetsarRdsLabControl> control;
    if(FAILED(listener->QueryInterface(__uuidof(IRetsarRdsLabControl),reinterpret_cast<void**>(control.put())))){std::cerr<<"lab control absent\n";CoUninitialize();return 9;}

    // Connect the layered stack onto the real bridge control.
    auto port=std::make_shared<seats::rds::LabBridgeSeatPort>(control.get());
    seats::runtime::windows::WindowsBridgeSeatExecutor executor(port);
    check(executor.domain()==Domain::Windows,"stack domain is WINDOWS");
    check(executor.providerEpoch()!="windows-bridge:<no-provider>","stack is bound to a real bridge control (epoch set)");
    check(executor.capabilities().sessionLifecycle==seats::Capability::NotImplemented,
        "stack exposes no physical capability (honest - bridge cannot prove ownership)");

    // SeatLifecycleEngine capability gate: Prepare must be Unsupported WITHOUT any
    // provider/control call, so no StartListen or protocol mock is needed here.
    SystemNonceSource nonces;auto suffix=nonces.next();
    auto root=std::filesystem::temp_directory_path()/("retsar-harness-"+suffix);
    std::filesystem::create_directory(root);
    auto journalPath=root/"journal.bin";
    DurableJournal journal(journalPath,JournalOpenMode::CreateNew);
    struct C:Clock{uint64_t nowMs()const override{return 1000;}} clock;
    struct N:NonceSource{unsigned n=0;std::string next()override{return "HARNESS-n-"+std::to_string(++n);}} nsrc;
    SeatLifecycleEngine engine(executor,journal,clock,nsrc);
    auto prep=engine.Prepare({"harness-seat",true,{"monitor-1"},{"keyboard-1"}},10000);
    check(prep.code==ResultCode::Unsupported,"engine Prepare is Unsupported (capability gate closed)");
    check(journal.records().empty(),"nothing persisted; no provider/control call happened");
    check(!engine.Status().operationalProvider,"status never claims operational multiseat");

    std::cout<<"TOTAL "<<passed<<" passed, "<<failed<<" failed. Real bridge binary + layered stack; "
        "no TermService, session creation, StartListen or device mutation.\n";
    std::error_code ec;std::filesystem::remove_all(root,ec);
    CoUninitialize();
    return failed?1:0;
}
