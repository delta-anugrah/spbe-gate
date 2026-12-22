import { GateView } from "../../gate/_parts/gate-view";

/** Gate Keluar Saja (Developer only): lane OUT on real devices, started by hand, so a truck that never came in through the gate can try the exit (held NO_OPEN_VISIT, allowed with a reason). */
export default function GateOutOnlyPage() {
  return <GateView view="devGateOut" simulate={false} outOnly />;
}
