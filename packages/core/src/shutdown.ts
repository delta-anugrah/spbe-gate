// managed by project-template: change it upstream
const SIGNALS = ["SIGTERM", "SIGINT"] as const;

export type SignalSource = {
  once(signal: (typeof SIGNALS)[number], listener: () => void): unknown;
};

export type ShutdownStep = { run: () => Promise<unknown>; failure: string };

export type ShutdownPlan = {
  steps: readonly ShutdownStep[];
  logger: { info(msg: string): void; error(obj: object, msg: string): void };
  exit: (code: number) => void;
};

async function shutDown(plan: ShutdownPlan): Promise<void> {
  const { steps, logger, exit } = plan;
  logger.info("shutting down");
  let code = 0;
  for (const step of steps) {
    try {
      await step.run();
    } catch (err) {
      logger.error({ err }, step.failure);
      code = 1;
    }
  }
  exit(code);
}

/** On the first SIGTERM or SIGINT: runs the steps in order, logs each failure, and exits 1 if any failed (PROD-4). */
export function installShutdownSteps(source: SignalSource, plan: ShutdownPlan): void {
  let started = false;
  const onSignal = () => {
    if (started) return;
    started = true;
    void shutDown(plan);
  };
  for (const signal of SIGNALS) source.once(signal, onSignal);
}
