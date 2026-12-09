#include "../src/lab/input-routing/windows_input_decode.hpp"
#include "../src/lab/input-routing/physical_input_router.hpp"
#include <iostream>
using namespace retsar::lab::input;
namespace {
unsigned passed = 0, failed = 0;
void check(bool value, const char* message) {
    if (value) ++passed; else { ++failed; std::cerr << "FAIL " << message << '\n'; }
}
void Keys() {
    std::size_t pos = 0; Event e;
    const std::uint8_t makeA[] = {0x1C};                                 // 'a' make
    check(DecodeKey(makeA, 1, pos, e) == DecodeResult::MadeKey, "simple make");
    check(e.kind == Kind::Key && e.code == 0x1C && e.down, "make code + down");
    pos = 0;
    const std::uint8_t brkA[] = {0xF0, 0x1C};                            // 'a' break
    check(DecodeKey(brkA, 2, pos, e) == DecodeResult::BrokeKey, "simple break");
    check(e.kind == Kind::Key && e.code == 0x1C && !e.down, "break code + up");
    pos = 0;
    const std::uint8_t extArrow[] = {0xE0, 0x75};                        // E0-extended
    check(DecodeKey(extArrow, 2, pos, e) == DecodeResult::MadeKey, "E0 extended make");
    check(e.code == 0xE075, "E0 bank encoded in code");
    pos = 0;
    const std::uint8_t loneE0[] = {0xE0};                                // trailing prefix
    check(DecodeKey(loneE0, 1, pos, e) == DecodeResult::NeedMore, "trailing prefix waits");
    pos = 0;
    const std::uint8_t e1pre[] = {0xE1, 0x1D};                           // E1 extended make
    check(DecodeKey(e1pre, 2, pos, e) == DecodeResult::MadeKey, "E1 extended make");
    check(e.code == 0xE11D, "E1 bank encoded in code");
    pos = 0;
    const std::uint8_t emptyEos[] = {0xE0, 0xE1};                        // E0 then E1
    check(DecodeKey(emptyEos, 2, pos, e) == DecodeResult::NeedMore, "pending after E0+E1");
}
void Mouse() {
    MouseDecoder m;
    std::size_t pos = 0; Event e;
    const std::uint8_t pressL[] = {0x09, 0x01, 0x02};                    // left on + delta
    check(m.Step(pressL, 3, pos, e) == DecodeResult::ButtonDown, "left button down");
    check(e.kind == Kind::Button && e.down && e.code == 1, "left button code");
    pos = 0;
    const std::uint8_t release[] = {0x00, 0x00, 0x00};                   // no buttons
    check(m.Step(release, 3, pos, e) == DecodeResult::ButtonUp, "left button release emitted");
    check(e.kind == Kind::Button && !e.down && e.code == 1, "release is ButtonUp on left");
    pos = 0;
    const std::uint8_t moveonly[] = {0x00, static_cast<std::uint8_t>(-3), 0x05};
    check(m.Step(moveonly, 3, pos, e) == DecodeResult::Motion, "motion without buttons");
    check(e.kind == Kind::Motion && e.x == -3 && e.y == 5, "signed motion delta preserved");
    pos = 0;
    MouseDecoder m2;
    const std::uint8_t overflow[] = {0x40, 0x01, 0x01};                  // x overflow bit 6
    check(m2.Step(overflow, 3, pos, e) == DecodeResult::Invalid, "overflow packet dropped");
    pos = 0;
    const std::uint8_t partial[] = {0x00, 0x01};                         // only 2 bytes
    check(m2.Step(partial, 2, pos, e) == DecodeResult::NeedMore, "short packet waits");
}
void RouterIntegration() {
    // Feed decoded button transitions into the real router: press to target,
    // then the decoder's explicit release must release the held owner.
    Router<> r(9);
    check(r.Begin({ {9, 22, 33, 7}, 1, 1000 }, 0, true), "admission");
    MouseDecoder m; std::size_t pos = 0; Event e;
    const std::uint8_t press[] = {0x01, 0, 0};
    while (m.Step(press, 3, pos, e) == DecodeResult::ButtonDown) {}
    check(r.Process(e, 1).destination == Destination::TargetQueue, "button press routed to target");
    pos = 0;
    const std::uint8_t release[] = {0x00, 0, 0};
    m.Step(release, 3, pos, e);
    // The router forwards the physical release to the target so the second half
    // of the pair is not dropped; the held owner is cleared on that up.
    check(r.Process(e, 2).destination == Destination::TargetQueue, "release is forwarded to the target");
}
}
int main() {
    Keys(); Mouse(); RouterIntegration();
    std::cout << "TOTAL " << passed << " passed, " << failed << " failed. "
                 "Pure byte decoders + router handoff; no Windows input API, hook, "
                 "driver, session or physical exclusivity is touched.\n";
    return failed ? 1 : 0;
}
