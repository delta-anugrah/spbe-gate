import { GateView } from "../gate/_parts/gate-view";

/** Gate langsung: the lane as a gate keeper works it on real devices, without the simulation panel. */
export default function LiveGatePage() {
  return <GateView view="gateLive" simulate={false} />;
}
