#pragma once
// WindowsSeatExecutor built on the laboratory RDS bridge. It consumes a SeatBridge
// abstraction (a thin adapter over IRetsarRdsLabControl) and translates every bridge
// observation through the pure, conservative ownership mapping in bridge_ownership.hpp.
//
// This executor is CONSERVATIVE by design: the lab bridge cannot prove physical
// ownership, so capabilities stay Unsupported/NotImplemented and acquire/ownership
// report Unknown/Uncertain wherever that proof is missing. It never claims to have
// created or owned a real Windows seat. It is the honest glue that lets the
// SeatLifecycleEngine drive a laboratory connection once a supervised live run
// provides the bridge events, without inventing production capability.
#include "bridge_ownership.hpp"
#include "../executor.hpp"
#include <cstdint>
#include <memory>
#include <string>
#include <optional>

namespace seats::runtime::windows {

// Pure seam over the RDS lab control so the executor can be unit-tested without
// COM, an RDS service, or any Windows session API. A real adapter implements the
// same calls against IRetsarRdsLabControl (StartExperiment/ContinueExperiment/
// CancelExperiment/DrainEvents). All methods are plain value calls.
struct SeatBridge {
    virtual ~SeatBridge()=default;
    // Start an experiment. Returns the decoded view for the given operation.
    virtual seats::rds::BridgeOwnershipView start(uint64_t operationId)=0;
    // Re-check the same experiment (ContinueExperiment). Returns latest view.
    virtual seats::rds::BridgeOwnershipView current(uint64_t operationId)=0;
    // Request a cancellation. Returns the post-cancel view.
    virtual seats::rds::BridgeOwnershipView cancel(uint64_t operationId)=0;
    // Best-effort provider identity. Stable for one bridge/epoch.
    virtual std::string epoch()const=0;
};

class WindowsBridgeSeatExecutor final:public SeatExecutor {
    std::shared_ptr<SeatBridge> bridge_;
    uint64_t nextOperation_=1;
public:
    explicit WindowsBridgeSeatExecutor(std::shared_ptr<SeatBridge> bridge):bridge_(std::move(bridge)){}
    Domain domain()const noexcept override{return Domain::Windows;}
    Capabilities capabilities()const noexcept override{
        // The laboratory bridge can launch a connection attempt but cannot prove
        // physical ownership, exclusive display, or independent input. Nothing that
        // requires such proof may be advertised as Available.
        Capabilities c;
        c.inventory=Capability::Unsupported;      // bridge is not an inventory source
        c.assignOutputs=Capability::NotImplemented;
        c.sessionLifecycle=Capability::NotImplemented; // no verifiable ownership
        c.independentInput=Capability::NotImplemented;
        c.seatLifecycle=Capability::NotImplemented;
        c.systemBackend=Capability::NotImplemented;
        return c;
    }
    std::string providerEpoch()const override{
        return bridge_?("windows-bridge:"+bridge_->epoch()):"windows-bridge:<no-provider>";
    }
    Availability inspect(const SeatConfig&)const override{
        // Without a connected, proven provider we can never claim a resource is free.
        return {false,0,"windows-bridge: laboratory connection cannot prove resource ownership; not usable as production inventory"};
    }
    AcquireResult acquire(const Acquisition& request)override{
        if(!bridge_)return {AcquireState::NoEffect,{},"windows-bridge: no provider"};
        const auto operation=nextOperation_++;
        const auto v=bridge_->start(operation);
        const auto state=toAcquireState(v);
        if(state==AcquireState::Created){
            OwnershipReceipt receipt{request,std::to_string(operation),"windows-bridge:lab-connection"};
            // ownership() below enforces Unknown if physical ownership unproven, so a
            // Created receipt here is a *connection* record, not a physical seat claim.
            return {AcquireState::Created,receipt,"windows-bridge: connection created (ownership unverified: "+std::to_string(operation)+")"};
        }
        if(state==AcquireState::NoEffect)return {AcquireState::NoEffect,{},"windows-bridge: final no effect (logon error/cancel)"};
        return {AcquireState::Uncertain,{},"windows-bridge: connection attempt pending/uncertain"};
    }
    Ownership ownership(const OwnershipReceipt& receipt)const override{
        if(!bridge_)return Ownership::Unknown;
        uint64_t operation=0;
        try{operation=static_cast<uint64_t>(std::stoull(receipt.resourceId));}catch(...){return Ownership::Unknown;}
        return toOwnership(bridge_->current(operation));
    }
    ReleaseResult release(const OwnershipReceipt& receipt,const std::string&)override{
        if(!bridge_)return {ReleaseState::Uncertain,"windows-bridge: no provider"};
        uint64_t operation=0;
        try{operation=static_cast<uint64_t>(std::stoull(receipt.resourceId));}catch(...){return {ReleaseState::Uncertain,"windows-bridge: cannot release unparsable receipt"};}
        const auto v=bridge_->cancel(operation);
        const auto s=toReleaseState(v);
        return {s,"windows-bridge: cancel observed (only a terminal Close/Disconnect is Released)"};
    }
    QueryResult query(const Acquisition&)const override{
        if(!bridge_)return {QueryState::Unknown,{},"windows-bridge: no provider"};
        const auto v=bridge_->current(nextOperation_>1?nextOperation_-1:1);
        const auto s=toQueryState(v);
        return {s,{},"windows-bridge: query conservative"};
    }
};

} // namespace seats::runtime::windows
