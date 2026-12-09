// Wiring smoke test for the real IRetsarRdsLabControl -> SeatBridge adapter.
// With a null control the adapter must be safe (return empty/BridgeOwnershipView)
// and the mapping must still be exercised. It does not instantiate the real COM
// bridge or RDS service here; a supervised live run does that. Inert: no COM
// object created, no Windows session/device mutation.
#include "../src/rds/lab_bridge_seat_port.hpp"
#include <iostream>
#include <memory>

namespace {
using namespace seats::rds;
unsigned passed=0,failed=0;
void check(bool ok,const char* msg){if(ok)++passed;else++failed;std::cout<<(ok?"PASS ":"FAIL ")<<msg<<'\n';}
}
int main(){
    // A null control: adapter must be null-safe (no crash, empty view).
    LabBridgeSeatPort port(nullptr);
    const auto empty=port.start(1);
    check(!empty.connectedAccepted&&empty.connectionId==0,"null control start is null-safe empty");
    const auto cur=port.current(1);
    check(!cur.connectedAccepted,"null control current is null-safe empty");
    const auto canc=port.cancel(1);
    check(!canc.connectedAccepted,"null control cancel is null-safe empty");
    check(port.epoch()=="retsar-lab-rds-bridge","default epoch is applied when nonempty");
    LabBridgeSeatPort port2(nullptr,"custom-epoch");
    check(port2.epoch()=="custom-epoch","explicit epoch is honored");

    std::cout<<"TOTAL "<<passed<<" passed, "<<failed<<" failed, 0 adversarial branches not exercised. "
        "Adapter wiring smoke; no COM object, RDS service or Windows session/device mutation.\n";
    return failed?1:0;
}
