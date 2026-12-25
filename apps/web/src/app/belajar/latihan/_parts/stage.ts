/** Moves the light and its card, frame by frame: the card fades out, the page scrolls, the light glides, the card fades in. Nothing on screen ever jumps. */

import {
  type Box,
  clip,
  ease,
  Glide,
  grow,
  holePath,
  placeCard,
  shrink,
  type Place,
  type Side,
} from "@/lib/learn/spot";

import { LoadWait } from "./load-wait";
import { boxOf, FAR, far, find, list, PAD, scrollTo, sight, sizeOf, unlist } from "./sight";
import { stopTyping, trim, trimmed } from "./trim";

export interface Scene {
  target: string | null;
  done: string | null;
  open: boolean; // a press on the lit part reaches it
  wait: boolean; // nothing to do but watch until `done`
}

export interface Watcher {
  swap: () => void; // the card is out of sight: show the next step's words
  met: (now: boolean) => void; // the step's `done`, whenever it changes
  lost: () => void; // the lit part never came, or went away
}

export interface Parts {
  shade: HTMLElement;
  ring: HTMLElement;
  block: HTMLElement;
  card: HTMLElement;
}

type Phase = "out" | "find" | "shut" | "scroll" | "glide" | "on";

const RADIUS = 14;
const FADE_MS = 160; // the card in or out
const OPEN_MS = 280; // the light open or shut: a wide one has far to grow
const GLIDE_MS = 450;
const SCROLL_MS = 360;
const STILL_FRAMES = 6; // the lit part has stopped moving: the drawer or form has finished opening
const LOST_MS = 6000;
const SETTLE_MS = 400; // out of place this long (the keyboard came up): scroll again
const MAX_SCROLLS = 3; // per step
const FRAME_MS = 32; // the most one frame may move things on: a busy tablet shows it slower, never in leaps
const MOVED = 0.5; // px
const POPUP = "dialog[open] .notice-modal"; // "Berhasil" / "Gagal"

export class Stage {
  private phase: Phase = "out";
  private since = 0;
  private clock = 0; // runs with the frames shown, not with the wall
  private last = 0;
  private frame = 0;
  private shown: Element | null = null; // what the light is on
  private readonly light: Glide;
  private readonly place: Glide;
  private side: Side | null = null;
  private box: Box = { x: 0, y: 0, w: 0, h: 0 };
  private openness = 0; // of the light: 0 shut, 1 open
  private shade = 0; // of the card: 0 out of sight, 1 in full
  private still = 0;
  private before: Box | null = null;
  private scrolls = 0;
  private scroll: { scroller: Element; from: number; to: number } | null = null;
  private missing = 0; // since when the lit part is not there
  private misplaced = 0;
  private readonly load: LoadWait;
  private popup: Element | null = null;
  private wasMet = false;
  private reached = false; // this step's part has been lit
  private readonly fade: number;
  private readonly open: number;

  constructor(
    private readonly parts: Parts,
    private scene: Scene,
    private readonly watcher: Watcher,
    private readonly calm: boolean, // the tablet asks for no motion
  ) {
    this.load = new LoadWait(parts.shade.parentElement);
    this.light = new Glide(FAR, calm ? 0 : GLIDE_MS);
    this.place = new Glide(FAR, calm ? 0 : GLIDE_MS);
    this.fade = calm ? 1 : FADE_MS;
    this.open = calm ? 1 : OPEN_MS;
    const run = (now: number): void => {
      this.tick(now);
      this.frame = requestAnimationFrame(run);
    };
    this.frame = requestAnimationFrame((now) => {
      this.last = now;
      this.go("find", 0);
      run(now);
    });
  }

  stop(): void {
    cancelAnimationFrame(this.frame);
  }

  /** The next step: the card leaves first, `swap` puts its new words in. */
  next(scene: Scene): void {
    this.scene = scene;
    this.go("out", this.clock);
  }

  /** Whether a press may reach the page: the light rests on something to press, and it is still there (a second tap must not fall on what comes after it). */
  get live(): boolean {
    if (this.phase !== "on" || !(this.scene.open || this.popup !== null)) return false;
    return this.wanted() !== null && this.wanted() === this.shown;
  }

  /** Whether `el` is what the lesson asks to press now. */
  lit(el: Node): boolean {
    return this.phase === "on" && this.popup === null && this.shown?.contains(el) === true;
  }

  private go(phase: Phase, now: number): void {
    this.phase = phase;
    this.since = now;
    this.still = 0;
    this.before = null;
    this.missing = 0;
    this.misplaced = 0;
  }

  private tick(at: number): void {
    const step = Math.min(at - this.last, FRAME_MS);
    this.last = at;
    const now = (this.clock += step);
    this.followPopup(now);
    const does: Record<Phase, () => void> = {
      out: () => this.leave(now),
      find: () => this.seek(now),
      shut: () => this.openness === 0 && this.go("scroll", now),
      scroll: () => this.roll(now),
      glide: () => this.arrive(now),
      on: () => this.stay(now),
    };
    if (this.phase === "find" && this.load.holds(now)) this.since = now;
    else does[this.phase]();
    this.draw(now, step);
  }

  /** "Berhasil" over the page: light it, so it can be closed; the lesson goes on once it is gone. */
  private followPopup(now: number): void {
    const popup = find(POPUP);
    if (popup === this.popup) return;
    if (popup === null && this.phase === "out") return;
    this.popup = popup;
    this.go(this.phase === "out" ? "out" : "find", now);
  }

  private leave(now: number): void {
    if (this.shade > 0) return; // the card is still in sight
    this.scrolls = 0;
    this.wasMet = false;
    this.reached = false;
    this.watcher.swap();
    this.go("find", now);
  }

  private wanted(): Element | null {
    return this.popup ?? find(this.scene.target);
  }

  private seek(now: number): void {
    const el = this.wanted();
    if (el === null) return this.seekNothing(now);
    if (this.popup === null) stopTyping(el);
    if (!this.rests(el)) return;
    const { card } = this.parts;
    const to = this.scrolls < MAX_SCROLLS && this.popup === null ? scrollTo(el, card) : null;
    if (to !== null) {
      this.scrolls += 1;
      this.scroll = { scroller: to.scroller, from: to.scroller.scrollTop, to: to.top };
      return this.go("shut", now);
    }
    if (el !== this.shown && this.halfShut) return;
    this.shown = el;
    this.go("glide", now);
  }

  /** Nothing to light: none is asked for, the step got done as its part went (a slow save), or it is lost. */
  private seekNothing(now: number): void {
    if (this.reached && this.judge()) return; // not before: "the form is gone" also holds while it has yet to come
    if (this.scene.target === null) this.go("glide", now);
    else if (now - this.since > LOST_MS) this.lose();
  }

  /** Half shut over the last part: it closes there first, then opens over the next. */
  private get halfShut(): boolean {
    return this.openness > 0 && this.openness < 1;
  }

  /** Whether the part has stood still long enough to be lit. */
  private rests(el: Element): boolean {
    const box = boxOf(el);
    const was = this.before;
    this.before = box;
    const moved =
      was === null || list(box).some((v, i) => Math.abs(v - (list(was)[i] ?? 0)) > MOVED);
    this.still = moved ? 0 : this.still + 1;
    return this.still >= STILL_FRAMES;
  }

  private roll(now: number): void {
    const s = this.scroll;
    if (s === null) return this.go("find", now);
    const t = this.calm ? 1 : Math.min(1, (now - this.since) / SCROLL_MS);
    s.scroller.scrollTop = s.from + (s.to - s.from) * ease(t);
    if (t < 1) return;
    this.scroll = null;
    this.go("find", now);
  }

  private arrive(now: number): void {
    const el = this.wanted();
    // the page drew it anew on the way: the light would wait for a part that is gone
    if (el !== this.shown && (el !== null || this.scene.target !== null))
      return this.go("find", now);
    const there = el === null ? this.openness === 0 : this.openness === 1;
    if (!there || this.light.moving || this.shade > 0) return; // the card changes place and size out of sight
    this.reached = true;
    this.go("on", now);
  }

  /** Tells the lesson when the step's `done` changes; whether it moved on because of it. */
  private judge(): boolean {
    const { done } = this.scene;
    const met = done !== null && document.querySelector(done) !== null;
    if (met === this.wasMet) return false;
    this.wasMet = met;
    this.watcher.met(met);
    return this.phase === "out";
  }

  private stay(now: number): void {
    if (this.judge()) return;
    const el = this.wanted();
    if (this.scene.target === null && this.popup === null) return;
    if (el === null) {
      // gone: a moment for it to come back, then look again
      if (this.missing === 0) this.missing = now;
      if (now - this.missing > SETTLE_MS) this.go("find", now);
      return;
    }
    this.shown = el; // drawn anew by the page: the light follows it
    this.missing = 0;
    this.keepInPlace(el, now);
  }

  /** The keyboard or a longer page pushed the lit part out of place, or took the card's room: once it rests, put it right. */
  private keepInPlace(el: Element, now: number): void {
    if (this.scene.wait && !this.wasMet) return; // the screen is still at work: put right once, when it is done
    const { card } = this.parts;
    const away = this.scrolls < MAX_SCROLLS && scrollTo(el, card) !== null;
    const off = this.popup === null && (away || !trimmed(card, this.hasRoom));
    if (!off) this.misplaced = 0;
    else if (this.misplaced === 0) this.misplaced = now;
    else if (now - this.misplaced > SETTLE_MS) this.go("find", now);
  }

  /** The card's place beside the light, as it is now. */
  private get spot(): Place {
    const light = this.scene.target !== null && this.shown ? this.cardLight(this.shown) : null;
    return placeCard(light, sizeOf(this.parts.card), sight(), this.side);
  }

  private readonly hasRoom = (): boolean => this.spot.fits;

  private lose(): void {
    this.scene = { target: null, done: null, open: false, wait: false };
    this.shown = null;
    this.watcher.lost();
    this.go("out", this.clock);
  }

  private draw(now: number, step: number): void {
    const toward = (from: number, on: boolean, ms: number) =>
      Math.min(1, Math.max(0, from + (on ? step : -step) / ms));
    const lit = this.followLight(now, step / this.open);
    this.openness = toward(this.openness, lit, this.open);
    this.shade = toward(this.shade, this.phase === "on" && this.popup === null, this.fade);
    this.drawLight();
    this.drawCard(now);
  }

  /** The light's box on its way to the lit part; whether it should be open. */
  private followLight(now: number, by: number): boolean {
    const el = this.shown;
    if (!el?.checkVisibility() || this.leaving(el)) return false;
    const goal = list(this.goal(el));
    if (this.openness <= by) this.light.jump(goal);
    this.box = unlist(this.light.next(goal, now));
    if (this.phase === "shut" || this.phase === "scroll") return false;
    return this.phase === "out" || this.phase === "find" || this.wanted() === el;
  }

  /** Pressed and sliding away (the drawer shuts), or no longer asked for: the light closes where it is, it does not chase. */
  private leaving(el: Element): boolean {
    return (
      (this.phase === "out" || this.wanted() !== el) &&
      (this.openness < 1 || far(this.goal(el), this.box))
    );
  }

  private goal(el: Element): Box {
    return clip(grow(boxOf(el), PAD), sight());
  }

  /** What the card stands beside: the lit part, or where it was if the page has just taken it away. */
  private cardLight(el: Element): Box {
    return el.checkVisibility() ? this.goal(el) : this.box;
  }

  private drawLight(): void {
    const { shade, ring, block } = this.parts;
    const hole = shrink(this.box, this.openness);
    const all = { w: window.innerWidth, h: window.innerHeight };
    shade.style.clipPath = `path(evenodd, "${holePath(all, hole, RADIUS)}")`;
    ring.style.transform = `translate(${hole.x}px, ${hole.y}px)`;
    ring.style.width = `${hole.w}px`;
    ring.style.height = `${hole.h}px`;
    ring.style.opacity = String(this.openness);
    ring.classList.toggle("press", this.live && this.popup === null);
    block.style.display = this.live ? "none" : "block";
  }

  private drawCard(now: number): void {
    const { card } = this.parts;
    if (this.shade === 0) trim(card, this.hasRoom);
    const { spot } = this;
    // out of sight it goes straight to its place; in sight it follows, and stays put while it leaves
    if (this.shade === 0) this.place.jump([spot.x, spot.y]);
    if (this.phase === "on" || this.shade === 0) {
      this.side = spot.side;
      this.at = this.place.next([spot.x, spot.y], now);
    }
    const [x = 0, y = 0] = this.at;
    card.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    card.style.opacity = String(this.shade);
    // pressable only once fully there: a late second tap on the last part must not hit its "Keluar latihan"
    card.dataset.shown = String(this.phase === "on" && this.popup === null && this.shade === 1);
  }

  private at: readonly number[] = [0, 0]; // the card's corner
}
