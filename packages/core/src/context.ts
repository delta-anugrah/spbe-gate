// managed by project-template: change it upstream
import { AsyncLocalStorage } from "node:async_hooks";

export type RequestContext = {
  requestId: string;
  route?: string;
  method?: string;
  userId?: string;
  tenantId?: string;
};

export const requestContext = new AsyncLocalStorage<RequestContext>();

export function runWithContext<T>(ctx: RequestContext, fn: () => T): T {
  return requestContext.run(ctx, fn);
}

export function currentContext(): RequestContext | undefined {
  return requestContext.getStore();
}
