// Puts the handover sheet in Anki's finished page, under its message, so that it
// scrolls with the page and leaves room for what other add-ons put there.
// handover.py draws the pictures and calls this. All positions are in pixels of
// the original artwork.
(sheet) => {
    const ID = "ward-round-sheet";
    const WAIT_MS = 3000; // for the message, before going ahead without it

    const part = (kind, looks, inside) => {
        const element = document.createElement(kind);
        Object.assign(element.style, { position: "absolute", ...looks });
        inside.append(element);
        return element;
    };
    const layer = (src, inside, alt = "") => {
        const image = part("img", { inset: 0, width: "100%", height: "100%" }, inside);
        image.src = src;
        image.alt = alt;
        return image;
    };

    function build() {
        const root = document.createElement("section");
        root.id = ID;
        Object.assign(root.style, {
            position: "relative",
            overflow: "hidden",
            flex: "none",
            // as big as fits under the usual message, but not tiny in a small window
            width: "min(100%, 760px, max(84vh, 194vh - 580px))",
            aspectRatio: `${sheet.width} / ${sheet.height}`,
            margin: "0 auto",
        });
        layer(sheet.board, root, sheet.words);
        if (sheet.badge) {
            const badge = layer(sheet.badge, root);
            if (sheet.bobs) {
                const frames = sheet.bobs.map((y) => ({
                    transform: `translateY(${(100 * y) / sheet.height}%)`,
                    easing: "steps(1, end)",
                }));
                badge.animate([...frames, frames[0]], {
                    duration: sheet.bobMs * frames.length,
                    iterations: Infinity,
                });
            }
        }
        for (const [name, words, x, y, w, h] of sheet.buttons) {
            const looks = {
                left: `${(100 * x) / sheet.width}%`,
                top: `${(100 * y) / sheet.height}%`,
                width: `${(100 * w) / sheet.width}%`,
                height: `${(100 * h) / sheet.height}%`,
                minWidth: 0,
                margin: 0,
                padding: 0,
                border: 0,
                background: "none",
                boxShadow: "none",
                cursor: "pointer",
            };
            const button = part("button", looks, root);
            button.dataset.name = name;
            button.ariaLabel = words;
            button.onclick = () => pycmd(name);
        }
        return root;
    }

    function stamp(root) {
        const image = layer(sheet.stamp, root);
        image.style.pointerEvents = "none";
        const landed = () => {
            root.dataset.stamp = "landed";
            confetti(root);
            pycmd(sheet.stamped);
        };
        if (!sheet.stampMs) return landed();
        root.dataset.stamp = "waiting";
        image.style.visibility = "hidden";
        const [x, y] = sheet.stampAt;
        image.style.transformOrigin = `${(100 * x) / sheet.width}% ${(100 * y) / sheet.height}%`;
        setTimeout(() => {
            image.style.visibility = "";
            const press = image.animate(
                [
                    { transform: "scale(2.2)", opacity: 0.15 },
                    { transform: "none", opacity: 1 },
                ],
                { duration: sheet.stampMs, easing: `steps(${sheet.stampSteps})` },
            );
            press.onfinish = landed;
        }, sheet.stampWaitMs);
    }

    // The same as draw() in confetti.py.
    function confetti(root) {
        if (!sheet.confetti) return;
        const { pieces, seconds, drag } = sheet.confetti;
        const canvas = part("canvas", { inset: 0, width: "100%", height: "100%" }, root);
        canvas.style.pointerEvents = "none";
        canvas.width = root.clientWidth * devicePixelRatio;
        canvas.height = root.clientHeight * devicePixelRatio;
        const p = canvas.getContext("2d");
        p.scale(canvas.width / sheet.width, canvas.height / sheet.height);
        root.dataset.confetti = "flying";
        const began = performance.now();
        const draw = (now) => {
            const t = Math.max(0, now - began) / 1000;
            if (t >= seconds || !root.isConnected) {
                canvas.remove();
                root.dataset.confetti = "done";
                return;
            }
            const pushed = (1 - Math.exp(-drag * t)) / drag;
            p.clearRect(0, 0, sheet.width, sheet.height);
            p.globalAlpha = Math.min(1, (seconds - t) / 0.6);
            for (const [x, across, y, up, fall, colour, spin] of pieces) {
                const flat = Math.floor(t * 6 + spin * 4) % 2;
                const [w, h] = flat ? [3, 2] : spin > 0.5 ? [2, 3] : [3, 1];
                p.fillStyle = colour;
                p.fillRect(
                    Math.round(x + across * pushed),
                    Math.round(y + up * pushed + fall * t * t),
                    w,
                    h,
                );
            }
            requestAnimationFrame(draw);
        };
        requestAnimationFrame(draw);
    }

    // Anki fills in its message a moment after the page has loaded.
    if (window.wardRoundSheet === sheet.id) return;
    window.wardRoundSheet = sheet.id; // a later one takes over from this
    const began = performance.now();
    (function place() {
        if (window.wardRoundSheet !== sheet.id) return;
        let message = document.querySelector(".congrats");
        if (!message && performance.now() - began < WAIT_MS) {
            setTimeout(place, 30);
            return;
        }
        document.getElementById(ID)?.remove();
        const root = build();
        while (message && message.parentElement !== document.body) message = message.parentElement;
        if (message) message.after(root);
        else document.body.append(root);
        stamp(root);
    })();
}
