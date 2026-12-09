#pragma once
// Real IRetsarRdsLabControl -> SeatBridge adapter. This turns the in-process
// laboratory RDS bridge into the SeatBridge seam consumed by
// WindowsBridgeSeatExecutor. It is deliberately thin: it forwards start/current/
// cancel to the bridge control and decodes the outcome via bridge_ownership.
// It does NOT prove physical ownership (the bridge cannot); the mapping keeps
// that Unknown. This class owns no listener lifecycle - the caller supplies a
// listening, authenticated control.
#include "bridge_ownership.hpp"
#include "windows_bridge_executor.hpp"
#include "native_rds_bridge.hpp"
#include <objbase.h>
#include <string>
#include <cstdint>

namespace seats::rds {

class LabBridgeSeatPort final : public seats::runtime::windows::SeatBridge {
    IRetsarRdsLabControl* control_; // borrowed; caller owns its lifecycle
    std::string epoch_;
public:
    explicit LabBridgeSeatPort(IRetsarRdsLabControl* control,std::string epoch="retsar-lab-rds-bridge")
        :control_(control),epoch_(std::move(epoch)){
        if(control_&&epoch_.empty())epoch_="retsar-lab-rds-bridge";
    }
    // MTA requirement: the caller must run experiment calls outside an RDS
    // notification and on an MTA apartment (see native_rds_bridge contract).
    BridgeOwnershipView start(uint64_t operationId)override{
        (void)operationId; // only forwarded to the control when one is present
        if(!control_)return{};
        ExperimentOutcome outcome{};
        const auto hr=control_->StartExperiment(TRUE,operationId,&outcome);
        (void)hr;                // failed/ pending is captured by the outcome flags
        return decodeOutcome(outcome);
    }
    BridgeOwnershipView current(uint64_t operationId)override{
        (void)operationId; // ContinueExperiment carries its own state
        if(!control_)return{};
        ExperimentOutcome outcome{};
        const auto hr=control_->ContinueExperiment(&outcome);
        (void)hr;
        return decodeOutcome(outcome);
    }
    BridgeOwnershipView cancel(uint64_t operationId)override{
        (void)operationId; // cancellation is not parameterized by a single id on the bridge
        if(!control_)return{};
        const auto hr=control_->CancelExperiment();
        (void)hr;
        // Cancel alone does not prove teardown; fetch the latest outcome + events.
        ExperimentOutcome outcome{};
        control_->ContinueExperiment(&outcome);
        BridgeOwnershipView v=decodeOutcome(outcome);
        v.cancellationRequested=true;
        // A terminal Close/Disconnect event may be pending in the queue; drain it.
        BridgeEvent events[EventCapacity]{};ULONG count=0;ULONGLONG dropped=0;
        if(SUCCEEDED(control_->DrainEvents(events,EventCapacity,&count,&dropped))){
            for(ULONG i=0;i<count;++i){
                if(events[i].kind==EventKind::ConnectionClosed||events[i].kind==EventKind::DisconnectObserved
                   ||events[i].kind==EventKind::BrokenConnectionReturned)v.connectionClosed=true;
                if(events[i].kind==EventKind::LogonErrorRedirectorObserved)v.logonErrorRedirectorObserved=true;
            }
        }
        return v;
    }
    std::string epoch()const override{return epoch_;}
};

} // namespace seats::rds
