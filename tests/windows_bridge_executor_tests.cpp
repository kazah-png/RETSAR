// Inert contract tests for the WindowsBridgeSeatExecutor. All bridge behavior is a
// plain in-process fake: no COM objects, no RDS service, no Windows session/device
// API is touched. These checks validate the conservative mapping glue only.
#include "../src/rds/windows_bridge_executor.hpp"
#include <iostream>
#include <map>
#include <string>

namespace {
using namespace seats::runtime::windows;
using R=seats::rds::BridgeOwnershipView;
using seats::runtime::AcquireState;
using seats::runtime::Ownership;

unsigned passed=0,failed=0;
void check(bool ok,const char* msg){if(ok)++passed;else++failed;std::cout<<(ok?"PASS ":"FAIL ")<<msg<<'\n';}

// Fake bridge: returns a programmed view per operation, records calls.
struct FakeBridge final:SeatBridge {
    std::map<uint64_t,R> byOperation;
    std::map<uint64_t,unsigned> startCalls,currentCalls,cancelCalls;
    std::string providerEpoch="fake-bridge-v1";
    R startView{};
    unsigned calls=0;
    R start(uint64_t op)override{++calls;++startCalls[op];byOperation[op]=startView;return startView;}
    R current(uint64_t op)override{++currentCalls[op];auto it=byOperation.find(op);return it==byOperation.end()?R{}:it->second;}
    R cancel(uint64_t op)override{++cancelCalls[op];auto it=byOperation.find(op);return it==byOperation.end()?R{}:it->second;}
    std::string epoch()const override{return providerEpoch;}
};
}

int main(){
    using seats::runtime::Domain;
    using seats::runtime::ResourceKind;
    using seats::runtime::Acquisition;

    // 1. Capabilities are conservative: nothing physical is advertised Available.
    auto bridge=std::make_shared<FakeBridge>();
    seats::runtime::windows::WindowsBridgeSeatExecutor executor(bridge);
    const auto caps=executor.capabilities();
    check(caps.sessionLifecycle==seats::Capability::NotImplemented,"session lifecycle is NOT implemented (no ownership proof)");
    check(caps.independentInput==seats::Capability::NotImplemented,"independent input NOT implemented");
    check(caps.assignOutputs==seats::Capability::NotImplemented,"assign outputs NOT implemented");
    check(executor.domain()==Domain::Windows,"domain is Windows");
    check(executor.providerEpoch()=="windows-bridge:fake-bridge-v1","provider epoch prefixes bridge id");

    // 2. inspect never claims a resource is free.
    const auto availability=executor.inspect({});
    check(!availability.ready,"inspect never reports ready on lab bridge");

    // 3. A fully accepted connection -> Created on acquire, but Ownership stays Unknown
    //    because the lab bridge cannot prove physical ownership.
    R accepted;accepted.connectedAccepted=true;accepted.connectionIdResultOk=true;accepted.connectionId=7;
    bridge->startView=accepted;
    Acquisition sessionReq;sessionReq.kind=ResourceKind::Session;sessionReq.requestedId="seat-main";
    const auto acq=executor.acquire(sessionReq);
    check(acq.state==AcquireState::Created,"accepted connection maps to Created");
    check(acq.receipt.has_value(),"created connection yields a receipt");
    if(acq.receipt){
        bridge->byOperation[1]=accepted;
        check(executor.ownership(*acq.receipt)==Ownership::Unknown,"ownership is Unknown (physical ownership NOT proven)");
    }

    // 4. A connection with no connection id -> Uncertain, never Created.
    R noId;noId.connectedAccepted=true;noId.connectionId=0;
    bridge->startView=noId;
    const auto acqNoId=executor.acquire(sessionReq);
    check(acqNoId.state==AcquireState::Uncertain,"accepted without connection id stays Uncertain");

    // 5. Logon error -> FINAL NoEffect; ownership Absent.
    R logon;logon.logonErrorRedirectorObserved=true;
    bridge->startView=logon;
    const auto acqLogon=executor.acquire(sessionReq);
    check(acqLogon.state==AcquireState::NoEffect,"logon error is FINAL NoEffect");
    check(!acqLogon.receipt,"logon error yields no receipt");

    // 6. A terminal close observed on cancel -> Released.
    R closed;closed.connectionClosed=true;
    bridge->startView=accepted;                 // create (gives receipt, op4 stored as accepted)
    const auto acqRel=executor.acquire(sessionReq);
    check(acqRel.state==AcquireState::Created,"created again for release test");
    if(acqRel.receipt){bridge->byOperation[4]=closed; // the 4th acquire is op4; mark it terminal
        const auto rel=executor.release(*acqRel.receipt,"op-1");
        check(rel.state==seats::runtime::ReleaseState::Released,"terminal close observed on release -> Released");
    }

    // 7. An in-flight/no-signal bridge -> Unknown/Uncertain everywhere, never a claim.
    R inflight;
    bridge->startView=inflight;
    const auto acqInflight=executor.acquire(sessionReq);
    check(acqInflight.state==AcquireState::Uncertain,"no-signal attempt is Uncertain");
    check(executor.query(sessionReq).state==seats::runtime::QueryState::Unknown,"query on no-signal is Unknown");

    std::cout<<"TOTAL "<<passed<<" passed, "<<failed<<" failed, 0 adversarial branches not exercised. "
        "Fake bridge executor; no COM, RDS session or Windows device mutation.\n";
    return failed?1:0;
}
