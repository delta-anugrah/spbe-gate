/** The lesson's own layer over the page, the menu drawer and any open form. */

const modals = (): HTMLDialogElement[] => [
  ...document.querySelectorAll<HTMLDialogElement>("dialog:modal"),
];

/** A popover over the whole window. While a modal form is open everything outside it is inert, so the layer moves into the form opened last and out again when it closes, before the browser paints. */
export class Host {
  readonly el = document.createElement("div");
  private opened: HTMLDialogElement[] = []; // in the order they opened
  private readonly watch = new MutationObserver(() => this.settle());

  constructor() {
    this.el.className = "tour";
    this.el.popover = "manual";
    // a press on the lesson is not one on the form it sits in
    this.el.addEventListener("click", (e) => e.stopPropagation());
    this.settle();
    this.watch.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["open"],
    });
  }

  remove(): void {
    this.watch.disconnect();
    this.el.remove();
  }

  private settle(): void {
    const now = modals();
    this.opened = [
      ...this.opened.filter((d) => now.includes(d)),
      ...now.filter((d) => !this.opened.includes(d)),
    ];
    const home = this.opened.at(-1) ?? document.body;
    if (this.el.parentElement !== home) home.append(this.el);
    if (!this.el.matches(":popover-open")) this.el.showPopover();
  }
}
