import { audioOutput, outputIn, saveAudioOutput } from "@/server/audio-output";
import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => audioOutput(db()));
}

export function PUT(req: Request): Promise<Response> {
  return respond(async () => {
    await saveAudioOutput(db(), staffOf(req), (await body(req, outputIn)).output);
    return audioOutput(db());
  });
}
