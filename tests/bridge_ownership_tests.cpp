// Contract tests for the pure bridge->SeatLifecycleEngine ownership mapping.
// These run entirely in-process with plain value fixtures: no COM objects, no
// RDS service, and no Windows session or device API is touched.
#include "../src/rds/bridge_ownership.hpp"
#include <iostream>

namespace {
using namespace seats::rds;
unsigned passed=0,failed=0;
void check(bool condition,const char* message){
    if(condition)++passed;else++failed;
    std::cout<<(condition?"PASS ":"FAIL ")<<message<<'\n';
}
seats::runtime::AcquireState acq(const BridgeOwnershipView& v){return toAcquireState(v);}
}

int main(){
    using namespace seats::runtime;

    // 1. A fully accepted connection produces Created on acquire and stays
    //    Unknown on ownership (physical ownership is NOT provable by this bridge).
    BridgeOwnershipView connected;
    connected.connectedAccepted=true;connected.connectionIdResultOk=true;connected.connectionId=77;
    check(acq(connected)==AcquireState::Created,"accepted+connectionId maps to Created");
    check(toOwnership(connected)==Ownership::Unknown,"observed live session is Unknown, not Owned (bridge cannot prove physical ownership)");
    check(toQueryState(connected)==QueryState::Unknown,"observed live session query is Unknown, not Owned");

    // 2. Logon error is a FINAL no-effect and releases report Absent.
    BridgeOwnershipView logonError;
    logonError.logonErrorRedirectorObserved=true;
    check(acq(logonError)==AcquireState::NoEffect,"logon error is FINAL NoEffect");
    check(toOwnership(logonError)==Ownership::Absent,"logon error yields Absent ownership");
    check(toQueryState(logonError)==QueryState::NoEffectFinal,"logon error yields FINAL no-effect query");
    check(toReleaseState(logonError)==ReleaseState::Absent,"logon error yields Absent release");

    // 3. Cancellation before any accepted connection is FINAL no-effect/Absent.
    BridgeOwnershipView cancelled;
    cancelled.cancellationRequested=true;
    check(acq(cancelled)==AcquireState::NoEffect,"pre-connect cancellation is FINAL NoEffect");
    check(toOwnership(cancelled)==Ownership::Absent,"pre-connect cancellation Absent");
    check(toReleaseState(cancelled)==ReleaseState::Absent,"pre-connect cancellation Absent release");

    // 4. A terminal close/disconnect is a positive release end.
    BridgeOwnershipView closed;
    closed.connectionClosed=true;
    check(toReleaseState(closed)==ReleaseState::Released,"terminal close maps to Released");
    check(toOwnership(closed)==Ownership::Absent,"terminal close yields Absent ownership");
    check(acq(closed)==AcquireState::NoEffect,"terminal close is FINAL NoEffect on acquire");

    // 5. Broken connection is also a terminal Absent/Released end.
    BridgeOwnershipView broken;
    broken.brokenConnectionReturned=true;
    check(toOwnership(broken)==Ownership::Absent,"broken connection yields Absent");
    check(toReleaseState(broken)==ReleaseState::Released,"broken connection maps to Released");

    // 6. An in-flight attempt with no positive signal is Uncertain (never create).
    BridgeOwnershipView inflight;
    check(acq(inflight)==AcquireState::Uncertain,"no positive signal is Uncertain on acquire");
    check(toOwnership(inflight)==Ownership::Unknown,"no positive signal is Unknown ownership");
    check(toQueryState(inflight)==QueryState::Unknown,"no positive signal is Unknown query");
    check(toReleaseState(inflight)==ReleaseState::Uncertain,"no positive signal is Uncertain release");

    // 7. Accepting the connection but failing to read a connection id cannot be
    //    treated as created - it remains Uncertain (no connection id to bind).
    BridgeOwnershipView acceptedNoId;
    acceptedNoId.connectedAccepted=true;acceptedNoId.connectionIdResultOk=false;acceptedNoId.connectionId=0;
    check(acq(acceptedNoId)==AcquireState::Uncertain,"accepted without connection id is Uncertain, never Created");
    check(toOwnership(acceptedNoId)==Ownership::Unknown,"accepted without connection id is Unknown");

    // 8. decodeOutcome round-trips the scalar flags.
    ExperimentOutcome outcome{};
    outcome.onConnectedAccepted=TRUE;outcome.connectionIdResult=S_OK;outcome.connectionId=7;
    outcome.readyAccepted=TRUE;outcome.logonErrorRedirectorObserved=TRUE;
    const auto v=decodeOutcome(outcome);
    check(v.connectedAccepted&&v.connectionId==7&&v.connectionIdResultOk,"decodeOutcome reads accepted + connection id");
    check(v.readyAccepted&&v.logonErrorRedirectorObserved,"decodeOutcome reads ready + logon error");
    check(v.hasSession==false,"decodeOutcome keeps physical ownership unproven (never infers it)");

    std::cout<<"TOTAL "<<passed<<" passed, "<<failed<<" failed, 0 adversarial branches not exercised. "
        "Provider mapping only; no COM, RDS session or Windows device mutation.\n";
    return failed?1:0;
}
