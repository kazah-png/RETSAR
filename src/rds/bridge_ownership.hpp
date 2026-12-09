#pragma once
// Pure, in-memory mapping from a laboratory RDS bridge outcome + event stream to
// the SeatLifecycleEngine contract states (executor.hpp). This translation is
// deliberately CONSERVATIVE: it never manufactures authoritative ownership. Where
// the bridge stream cannot positively establish a state, it returns Unknown or
// Uncertain - never Owned, and never a definitive Absent without real evidence.
// Absence of proof is not treated as proof of absence.
//
// This header is header-only and free of COM/protocol I/O. It depends only on the
// bridge's outcome/event value types so it can be unit-tested without a listener,
// an RDS service, or any Windows session API.
#include "native_rds_bridge.hpp"
#include "../executor.hpp"

namespace seats::rds {

// A condensed, already-decoded view of one bridge attempt. Everything here is a
// plain observed value; this struct knows nothing about COM objects or handles.
struct BridgeOwnershipView {
    bool connectedAccepted = false;   // OnConnected returned success AND a callback was retained
    bool connectionIdResultOk = false;// GetConnectionId returned success
    ULONG connectionId = 0;
    bool readyAccepted = false;       // OnReady returned success
    bool logonErrorRedirectorObserved = false;
    bool cancellationRequested = false;
    bool brokenConnectionReturned = false;
    bool connectionClosed = false;    // a Close/Disconnect terminal event was observed
    bool hasSession = false;          // bridge reported a WRDS_SESSION_ID
    HRESULT onConnectedResult = E_PENDING;
    HRESULT connectionIdResult = E_PENDING;
    HRESULT onReadyResult = E_PENDING;
};

// Decode a bridge ExperimentOutcome into the condensed view. This is pure: it
// copies scalar fields, calls nothing, allocates nothing.
inline BridgeOwnershipView decodeOutcome(const ExperimentOutcome& outcome) noexcept {
    BridgeOwnershipView v;
    v.connectedAccepted = outcome.onConnectedAccepted == TRUE;
    v.connectionIdResultOk = SUCCEEDED(outcome.connectionIdResult) && outcome.connectionId != 0;
    v.connectionId = outcome.connectionId;
    v.readyAccepted = outcome.readyAccepted == TRUE;
    v.logonErrorRedirectorObserved = outcome.logonErrorRedirectorObserved == TRUE;
    v.cancellationRequested = outcome.cancellationRequested == TRUE;
    v.onConnectedResult = outcome.onConnectedResult;
    v.connectionIdResult = outcome.connectionIdResult;
    v.onReadyResult = outcome.onReadyResult;
    // The laboratory bridge flags sessions but, per its own contract comment,
    // events cannot establish physical ownership. We therefore KEEP hasSession
    // as observed, but never let it imply Ownership::Owned.
    v.hasSession = outcome.sessionOwnershipProven == TRUE;
    return v;
}

// AcquireState translation for a single attempt.
//   Created   - the connection callback chain reached a retained connection and a
//               real connection id, AND no later terminal/cancel event contradicts it.
//   NoEffect  - FINAL and provable: a logon error or a terminal/cancelled event
//               ended the attempt before any connect was accepted.
//   Uncertain - anything in flight and not positively Established.
inline seats::runtime::AcquireState toAcquireState(const BridgeOwnershipView& v) noexcept {
    if (v.cancellationRequested && !v.connectedAccepted) return seats::runtime::AcquireState::NoEffect;
    if (v.logonErrorRedirectorObserved) return seats::runtime::AcquireState::NoEffect;
    if (v.connectionClosed) return seats::runtime::AcquireState::NoEffect;
    if (v.connectedAccepted && v.connectionIdResultOk && v.connectionId != 0) return seats::runtime::AcquireState::Created;
    return seats::runtime::AcquireState::Uncertain;
}

// Ownership is ONLY Owned when the bridge gives positive, current evidence of a
// live, matching session connection with no terminal event. Because the lab bridge
// explicitly does not prove physical ownership, this almost always returns Unknown;
// it will confidently return Absent only when a terminal event was observed.
inline seats::runtime::Ownership toOwnership(const BridgeOwnershipView& v) noexcept {
    if (v.connectionClosed || v.brokenConnectionReturned) return seats::runtime::Ownership::Absent;
    if (v.logonErrorRedirectorObserved || (v.cancellationRequested && !v.connectedAccepted))
        return seats::runtime::Ownership::Absent;
    if (v.connectedAccepted && v.connectionIdResultOk && v.connectionId != 0 && !v.cancellationRequested)
        return seats::runtime::Ownership::Unknown; // observed session, but physical ownership NOT proven by this bridge
    return seats::runtime::Ownership::Unknown;
}

// QueryState: a FINAL no-effect is only claimable when no operation remains; a
// live observed connection without proof is Unknown (never "Owned").
inline seats::runtime::QueryState toQueryState(const BridgeOwnershipView& v) noexcept {
    if (v.logonErrorRedirectorObserved || (v.cancellationRequested && !v.connectedAccepted))
        return seats::runtime::QueryState::NoEffectFinal;
    if (v.connectedAccepted && v.connectionIdResultOk && v.connectionId != 0 && !v.cancellationRequested)
        return seats::runtime::QueryState::Unknown;
    return seats::runtime::QueryState::Unknown;
}

// ReleaseState is only Released when a terminal Close/Disconnect was observed (the
// only outcome this bridge can present as a real end). Absent when a logon error or
// uncontested cancellation ended a never-accepted attempt. Everything else is
// Uncertain because the bridge cannot confirm a physical release.
inline seats::runtime::ReleaseState toReleaseState(const BridgeOwnershipView& v) noexcept {
    if (v.connectionClosed || v.brokenConnectionReturned) return seats::runtime::ReleaseState::Released;
    if (v.logonErrorRedirectorObserved || (v.cancellationRequested && !v.connectedAccepted))
        return seats::runtime::ReleaseState::Absent;
    return seats::runtime::ReleaseState::Uncertain;
}

} // namespace seats::rds
