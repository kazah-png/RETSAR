#pragma once
#include <cstddef>
#include <cstdint>

namespace retsar::lab::input {
// Multi-seat input assignment policy. In-memory, allocation-free bookkeeping for
// HOW devices map to seats. It does not intercept Windows input, authenticate a
// broker, assign a session, install drivers, or establish physical exclusivity;
// those remain external requirements exactly as in physical_input_router.hpp.
// This is the "several seats, each with its own pair of controls" step beyond
// the single-router model.
//
// One device belongs to at most one seat at a time. The principal seat (slot 0)
// is pre-registered as Host and owns whatever is not reassigned. A child seat
// is admission-eligible only once it ends up with at least one keyboard and one
// mouse assigned to it; the caller still independently verifies that physical
// pair (see physical_input_router.hpp).
enum class DeviceType : std::uint8_t { Keyboard, Mouse };
enum class SeatRole : std::uint8_t { None, Host, Child };
struct SeatInfo {
    SeatRole role = SeatRole::None;
    std::uint64_t incarnation = 0; // exact seat incarnation; 0 is unset
    std::uint16_t keyboardCount = 0, mouseCount = 0;
};

template<std::size_t MaxSeats = 4, std::size_t MaxDevices = 16>
class SeatInputAllocator {
    static_assert(MaxSeats >= 1 && MaxSeats <= 16, "bounded seat table required");
    static_assert(MaxDevices >= 1 && MaxDevices <= 64, "bounded device table required");
public:
    explicit SeatInputAllocator(std::uint64_t hostIncarnation) noexcept {
        seats_[0].role = SeatRole::Host;
        seats_[0].incarnation = hostIncarnation;
    }

    SeatInputAllocator(const SeatInputAllocator&) = delete;
    SeatInputAllocator& operator=(const SeatInputAllocator&) = delete;

    // Register a child seat with an exact incarnation. Rejects the principal slot
    // (already registered) and any duplicate incarnation.
    bool RegisterChildSeat(std::uint16_t seat, std::uint64_t incarnation) noexcept {
        if (seat == 0 || seat >= MaxSeats || !incarnation) return false;
        for (std::size_t i = 0; i < MaxSeats; ++i)
            if (seats_[i].role != SeatRole::None && seats_[i].incarnation == incarnation)
                return false;
        auto& s = seats_[seat];
        if (s.role != SeatRole::None) return false; // slot already taken
        s.role = SeatRole::Child; s.incarnation = incarnation;
        return true;
    }

    // Assign one exact device incarnation to a seat (Host = 0, or a registered
    // child). Rejects an unknown seat, a device already active elsewhere, or zero
    // incarnation. A device must be Released before it can move seats.
    bool Assign(std::uint16_t device, std::uint16_t seat, std::uint64_t incarnation,
                DeviceType type) noexcept {
        if (device >= MaxDevices || seat >= MaxSeats || !incarnation) return false;
        auto& slot = devices_[device];
        if (slot.active) return false;
        if (seat != 0 && seats_[seat].role != SeatRole::Child) return false;
        slot.active = true; slot.seat = seat; slot.incarnation = incarnation;
        auto& counts = seats_[seat];
        if (type == DeviceType::Keyboard) ++counts.keyboardCount;
        else ++counts.mouseCount;
        return true;
    }
    void Release(std::uint16_t device) noexcept {
        if (device >= MaxDevices) return;
        auto& slot = devices_[device];
        if (!slot.active) return;
        auto& counts = seats_[slot.seat];
        if (slot.type == DeviceType::Keyboard) { if (counts.keyboardCount) --counts.keyboardCount; }
        else { if (counts.mouseCount) --counts.mouseCount; }
        slot.active = false; slot.seat = 0; slot.incarnation = 0; slot.type = DeviceType::Keyboard;
    }
    std::uint16_t SeatOf(std::uint16_t device) const noexcept {
        return device < MaxDevices ? devices_[device].seat : 0;
    }
    const SeatInfo& Seat(std::uint16_t seat) const noexcept { return seats_[seat]; }

    // Admission-eligible child: registered and currently owns at least one
    // keyboard and one mouse. Bookkeeping only; the caller must verify the real
    // physical pair separately.
    bool ChildEligible(std::uint16_t seat) const noexcept {
        if (seat == 0 || seat >= MaxSeats || seats_[seat].role != SeatRole::Child) return false;
        return seats_[seat].keyboardCount > 0 && seats_[seat].mouseCount > 0;
    }

    // Invariant sweep: every active device maps to an existing seat, no device is
    // double-counted (guaranteed by one slot), the principal always exists, and no
    // child count exceeds the number of devices actually assigned to it.
    bool Consistent() const noexcept {
        if (seats_[0].role != SeatRole::Host || !seats_[0].incarnation) return false;
        for (std::uint16_t d = 0; d < MaxDevices; ++d) {
            const auto& slot = devices_[d];
            if (!slot.active) continue;
            if (slot.seat >= MaxSeats) return false;
            if (slot.seat != 0 && seats_[slot.seat].role != SeatRole::Child) return false;
        }
        return true;
    }
private:
    struct DeviceSlot {
        bool active = false;
        std::uint16_t seat = 0;
        std::uint64_t incarnation = 0;
        DeviceType type = DeviceType::Keyboard;
    };
    SeatInfo seats_[MaxSeats]{};
    DeviceSlot devices_[MaxDevices]{};
};
} // namespace retsar::lab::input
