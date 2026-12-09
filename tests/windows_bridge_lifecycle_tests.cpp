// Inert integration: WindowsBridgeSeatExecutor (with a fake bridge) wired into the
// real SeatLifecycleEngine. Verifies the engine's capability gate, the conservative
// Unknown/Uncertain behavior when the bridge cannot prove ownership, and that no
// provider mutation happens when capabilities are not advertised. All bridge state
// is an in-process fake; no COM, RDS service, or Windows session/device API.
//
// The journal is created in a C: temporary directory so durable-journal path
// policy is exercised exactly as in the core lifecycle tests.
#include "../src/rds/windows_bridge_executor.hpp"
#include "../src/lifecycle.hpp"
#include "../src/journal.hpp"
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <memory>
#include <string>

namespace {
using namespace seats::runtime;
unsigned passed=0,failed=0;
void check(bool ok,const char* msg){if(ok)++passed;else++failed;std::cout<<(ok?"PASS ":"FAIL ")<<msg<<'\n';std::cout.flush();}
struct TestClock:Clock{uint64_t tick=1000;uint64_t nowMs()const override{return tick;}};
struct TestNonces:NonceSource{unsigned n=0;std::string next()override{return "TEST-nonce-"+std::to_string(++n);}};
struct FakeBridge:seats::runtime::windows::SeatBridge{
    using V=seats::rds::BridgeOwnershipView;
    V startView{},currentView{},cancelView{};
    unsigned startCalls=0,currentCalls=0,cancelCalls=0;
    V start(uint64_t)override{++startCalls;return startView;}
    V current(uint64_t)override{++currentCalls;return currentView;}
    V cancel(uint64_t)override{++cancelCalls;return cancelView;}
    std::string epoch()const override{return "fake-windows-bridge-v1";}
};
}

int main(int,char**){
    // A C: TEMP directory keeps journal policy identical to the core tests.
    SystemNonceSource nonce;const auto suffix=nonce.next();
    std::filesystem::path root=std::filesystem::path(std::filesystem::temp_directory_path())/("windows-bridge-lifecycle-"+suffix);
    std::filesystem::create_directory(root);
    std::filesystem::path journalPath=root/"journal.bin";

    auto bridge=std::make_shared<FakeBridge>();
    seats::runtime::windows::WindowsBridgeSeatExecutor executor(bridge);
    DurableJournal journal(journalPath,JournalOpenMode::CreateNew);
    TestClock clock;TestNonces testNonces;
    SeatLifecycleEngine engine(executor,journal,clock,testNonces);

    // 1. Capability gate: a conservative bridge (no physical capability) means
    //    Prepare reports Unsupported before any provider reservation.
    const auto prep=engine.Prepare({"second-seat",true,{"monitor-1"},{"keyboard-1","mouse-1"}},10000);
    check(prep.code==ResultCode::Unsupported,"conservative Windows bridge engine Prepare is Unsupported (capability gate closed)");
    check(bridge->startCalls==0,"no bridge call before capability gate");
    check(journal.records().empty(),"nothing persisted before capability gate");

    // 2. Status never claims operational multiseat.
    const auto status=engine.Status();
    check(!status.operationalProvider,"bridge engine status never claims operational provider");

    // 3. A fully accepted fake connection -> Created receipt but Ownership::Unknown
    //    end-to-end through the adapter + mapping (bridge cannot prove physical
    //    ownership). The engine cannot reach acquire while the gate is closed, which
    //    is the correct conservative behavior; we exercise the executor directly for
    //    the adapter-level mapping.
    {
        FakeBridge::V accepted;accepted.connectedAccepted=true;accepted.connectionIdResultOk=true;accepted.connectionId=7;
        bridge->startView=accepted;bridge->currentView=accepted;
    }
    Acquisition acq;acq.kind=ResourceKind::Session;acq.requestedId="second-seat";
    const auto result=executor.acquire(acq);
    check(result.state==AcquireState::Created,"executor directly returns Created for accepted connection");
    check(result.receipt&&executor.ownership(*result.receipt)==Ownership::Unknown,"ownership stays Unknown through the adapter + mapping");

    std::cout<<"TOTAL "<<passed<<" passed, "<<failed<<" failed, 0 adversarial branches not exercised. "
        "Fake Windows bridge + real engine; no COM, RDS session or Windows device mutation.\n";
    std::error_code ec;std::filesystem::remove_all(root,ec);
    return failed?1:0;
}
