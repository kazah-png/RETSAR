#include "../src/model.hpp"
#include "../src/lab/input-routing/seat_input_allocator.hpp"
#include <iostream>
#include <vector>
using namespace seats;
using namespace retsar::lab::input;
namespace {
unsigned passed = 0, failed = 0;
void check(bool value, const char* message) {
    if (value) ++passed; else { ++failed; std::cerr << "FAIL " << message << '\n'; }
}
constexpr auto K = DeviceType::Keyboard;
constexpr auto M = DeviceType::Mouse;

// Build an allocator state that mirrors a validated SeatConfig: seat 0 is the
// principal (host), each enabled child seat owns its declared input devices.
// This is bookkeeping only; it does not intercept input or prove exclusivity.
// Returns false if the config is invalid or a seat could not be completed.
bool ConfigureFrom(SeatInputAllocator<>& a,
                   const std::vector<SeatConfig>& config,
                   std::uint64_t hostIncarnation) {
    if (!validateConfiguration(config).empty()) return false;
    std::size_t child = 1;
    std::uint16_t device = 0;
    for (const auto& seat : config) {
        if (!seat.enabled) continue;
        // Every enabled non-principal seat owns its devices here. The principal
        // seat (slot 0) is not expected in config; child slots start at 1.
        if (!a.RegisterChildSeat(static_cast<std::uint16_t>(child), hostIncarnation + child))
            return false;
        // Coarse type inference for the test: first device in a seat is treated
        // as keyboard, second as mouse, so a lone or single-device seat stays
        // ineligible. This mirrors the physical-pair requirement conservatively.
        DeviceType type = K;
        for (std::size_t i = 0; i < seat.inputDeviceIds.size(); ++i, ++device) {
            if (!a.Assign(device, static_cast<std::uint16_t>(child), 1000 + device, type))
                return false;
            type = M; // next device is the mouse in this two-pair model
        }
        ++child;
    }
    return a.Consistent();
}

void ValidConfigProducesCoherentAllocator() {
    SeatInputAllocator<> a(1);
    SeatConfig child;
    child.id = "SEAT-2"; child.enabled = true;
    child.monitorIds = {"DISPLAY-2"};
    child.inputDeviceIds = {"KB-2", "MOUSE-2"};
    std::vector<SeatConfig> config{child};
    check(validateConfiguration(config).empty(), "valid single-seat config passes model");
    check(ConfigureFrom(a, config, 1), "valid config configures the allocator coherently");
    check(a.ChildEligible(1), "seat owns a keyboard and a mouse -> eligible");
}
void DuplicateDeviceStopsAllocation() {
    SeatInputAllocator<> a(1);
    SeatConfig one, two;
    one.id = "SEAT-2"; one.monitorIds = {"DISPLAY-2"}; one.inputDeviceIds = {"KB-2", "MOUSE-2"};
    two.id = "SEAT-3"; two.monitorIds = {"DISPLAY-3"}; two.inputDeviceIds = {"MOUSE-2"};
    std::vector<SeatConfig> config{one, two};
    check(validateConfiguration(config).size() == 1, "duplicate mouse across seats rejected");
    check(!ConfigureFrom(a, config, 1), "invalid config never configures the allocator");
    // Nothing harmful was committed for the rejected config.
    check(a.Seat(1).keyboardCount == 0 && a.Seat(1).mouseCount == 0, "no partial commit on rejection");
}
void MissingMonitorStopsAllocation() {
    SeatInputAllocator<> a(1);
    SeatConfig child;
    child.id = "SEAT-2"; child.enabled = true;
    child.inputDeviceIds = {"KB-2", "MOUSE-2"}; // no monitor
    std::vector<SeatConfig> config{child};
    check(validateConfiguration(config).size() == 1, "no-monitor enabled seat is invalid");
    check(!ConfigureFrom(a, config, 1), "invalid config not applied");
}
void SingleDeviceCannotBeAPair() {
    SeatInputAllocator<> a(1);
    SeatConfig child;
    child.id = "SEAT-2"; child.enabled = true;
    child.monitorIds = {"DISPLAY-2"};
    child.inputDeviceIds = {"KB-2"}; // keyboard only
    std::vector<SeatConfig> config{child};
    check(validateConfiguration(config).empty(), "config itself is structurally fine");
    check(ConfigureFrom(a, config, 1), "allocator accepts it (model does not require the pair)");
    check(!a.ChildEligible(1), "runtime pair requirement keeps it ineligible without a mouse");
}
}
int main() {
    ValidConfigProducesCoherentAllocator();
    DuplicateDeviceStopsAllocation();
    MissingMonitorStopsAllocation();
    SingleDeviceCannotBeAPair();
    std::cout << "TOTAL " << passed << " passed, " << failed << " failed. "
                 "Model<->allocator integration bookkeeping only; no input intercept, "
                 "driver, broker, session or physical exclusivity established.\n";
    return failed ? 1 : 0;
}
