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
void MultiSeatSimultaneous() {
    SeatInputAllocator<> a(1);
    check(a.RegisterChildSeat(1, 21), "child 1 registered");
    check(a.RegisterChildSeat(2, 22), "child 2 registered");
    check(a.RegisterChildSeat(3, 23), "child 3 registered");
    // Three independent pairs, exclusive devices each.
    check(a.Assign(0, 1, 100, K) && a.Assign(1, 1, 101, M), "seat 1 pair");
    check(a.Assign(2, 2, 102, K) && a.Assign(3, 2, 103, M), "seat 2 pair");
    check(a.Assign(4, 3, 104, K) && a.Assign(5, 3, 105, M), "seat 3 pair");
    check(a.ChildEligible(1) && a.ChildEligible(2) && a.ChildEligible(3), "all three seats eligible concurrently");
    check(a.Consistent(), "three-seat allocator is consistent");
    check(a.SeatOf(0) == 1 && a.SeatOf(2) == 2 && a.SeatOf(4) == 3, "each device on its own seat");
    // A seat can be grown with another keyboard of its own.
    check(a.Assign(6, 2, 106, K), "extra device can be assigned to an existing seat");
    check(a.Seat(2).keyboardCount == 2, "second keyboard tallied for seat 2");
    a.Release(2);
    check(a.Seat(2).keyboardCount == 1, "release decrements the seated keyboard count");
    check(a.ChildEligible(2), "seat 2 stays eligible with its original mouse + remaining keyboard");
}
}
int main() {
    Basic(); Pairing(); Exclusivity(); Rejections(); MultiSeatSimultaneous();
    std::cout << "TOTAL " << passed << " passed, " << failed << " failed. "
                 "Seat assignment bookkeeping only; no input intercept, driver, "
                 "broker, session or physical exclusivity is established.\n";
    return failed ? 1 : 0;
}
