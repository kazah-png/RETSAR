#include "../src/lab/input-routing/seat_input_allocator.hpp"
#include <iostream>
using namespace retsar::lab::input;
namespace {
unsigned passed = 0, failed = 0;
void check(bool value, const char* message) {
    if (value) ++passed; else { ++failed; std::cerr << "FAIL " << message << '\n'; }
}
constexpr auto K = DeviceType::Keyboard;
constexpr auto M = DeviceType::Mouse;
void Basic() {
    SeatInputAllocator<> a(0xA1);
    check(a.Seat(0).role == SeatRole::Host, "principal seat is Host");
    check(a.Seat(0).incarnation == 0xA1, "host incarnation retained");
    check(a.Consistent(), "fresh allocator is consistent");
    check(!a.RegisterChildSeat(0, 5), "principal slot cannot be re-registered");
    check(!a.RegisterChildSeat(3, 0), "zero incarnation rejected");
    check(a.RegisterChildSeat(1, 7), "child seat 1 registered");
    check(!a.RegisterChildSeat(1, 8), "occupied slot refused");
    check(!a.RegisterChildSeat(2, 7), "duplicate incarnation refused");
    check(a.Seat(1).role == SeatRole::Child, "child role recorded");
    check(!a.ChildEligible(1), "no devices yet -> not eligible");
}
void Pairing() {
    SeatInputAllocator<> a(1);
    a.RegisterChildSeat(1, 9);
    check(a.Assign(0, 1, 100, K), "keyboard assigned to child");
    check(!a.ChildEligible(1), "keyboard alone is not a usable pair");
    check(a.Assign(2, 1, 200, M), "mouse assigned to same child");
    check(a.ChildEligible(1), "keyboard + mouse pair makes child eligible");
    check(a.Seat(1).keyboardCount == 1 && a.Seat(1).mouseCount == 1, "pair counts correct");
}
void Exclusivity() {
    SeatInputAllocator<> a(1);
    a.RegisterChildSeat(1, 11);
    a.RegisterChildSeat(2, 12);
    check(a.Assign(0, 1, 100, K), "kb to seat 1");
    check(!a.Assign(0, 2, 100, K), "same device cannot join second seat (still active)");
    check(a.SeatOf(0) == 1, "device stays on its first seat");
    a.Release(0);
    check(a.SeatOf(0) == 0, "release returns to host/neutral");
    check(!a.ChildEligible(1), "released device leaves child without its pair");
    check(a.Assign(0, 2, 100, K), "released device can join another seat");
    check(a.SeatOf(0) == 2, "device now on seat 2");
}
void Rejections() {
    SeatInputAllocator<> a(1);
    a.RegisterChildSeat(1, 3);
    check(!a.Assign(0, 7, 100, K), "unknown seat rejected");
    check(!a.Assign(0, 1, 0, K), "zero incarnation rejected");
    check(!a.Assign(99, 1, 100, K), "out-of-range device rejected");
    check(!a.ChildEligible(5), "unregistered child not eligible");
    check(a.Consistent(), "still consistent after rejected ops");
    check(!a.RegisterChildSeat(1, 4), "second register on taken seat refused");
}
}
int main() {
    Basic(); Pairing(); Exclusivity(); Rejections();
    std::cout << "TOTAL " << passed << " passed, " << failed << " failed. "
                 "Seat assignment bookkeeping only; no input intercept, driver, "
                 "broker, session or physical exclusivity is established.\n";
    return failed ? 1 : 0;
}
