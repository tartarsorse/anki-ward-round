// Draws the pictures to share, and plays the animations that lead up to them.
//
// A picture is drawn for a moment, in milliseconds since the animation began.
// The one to share is drawn at END, long after everything has landed, and is the
// only one with the Ward Round name along its foot.
//
// Places and sizes are in art pixels, which are 4 x 4 pixels of the picture.
// The size of lettering is in picture pixels to each pixel of a letter.

const ART = 4;
const WIDTH = 270;
const SCENE = 286; // the height without the foot
const HEIGHT = 337.5;
const END = 1e9;

const INK = "#2b2640";
const PAPER = "#fffdf7";
const GREY = "#6b6578";
const GOLD = "#f4c65a";
const CONFETTI = ["#c8403c", "#f4c65a", "#5ba97f", "#5b8bda", "#8a5cc4", "#ff9fb2"];
// one per rank, for lettering on paper
const PLAIN = ["#46527e", "#4d8c84", "#4d76b3", "#7a62a8", "#a8803a"];
// and for large lettering, from the top down. Consultant is polished gold.
const METAL = [
    ["#d3daf5", "#a3aede", "#6d7bbb", "#4b5894"],
    ["#b9e6dc", "#7cc8ba", "#4ea596", "#36806f"],
    ["#c0d6fa", "#83abec", "#4a7bd0", "#335da6"],
    ["#dcc6f6", "#b18ae2", "#8a5cc4", "#67409c"],
    ["#fff6c4", "#ffdf73", "#f2b430", "#fff0a0", "#ffcf45", "#d8941b", "#b97812"],
];
const RED = ["#ffc4bd", "#f58a80", "#de5a52", "#a93232"];
const PALE_GOLD = ["#ffffff", "#fff8d8", "#ffefab", "#ffe07c"];
const CONSULTANT = 4;

let g; // whatever is being drawn on
let time = END;
let night = false;
const images = {};

// Moments
//////////////////////////////////////////////////////////////////////

const still = () => time === END;
/** How far through something is, from 0 to 1. */
const part = (from, length) => Math.max(0, Math.min(1, (time - from) / length));
const easeOut = (p) => 1 - (1 - p) ** 3;
/** Goes a little too far, then back. */
const bounce = (p) => 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2;
const swing = (k = 1) => (still() ? 0 : Math.sin(time / 260) * 0.035 * k);

// Shapes, sprites and letters
//////////////////////////////////////////////////////////////////////

function box(x, y, w, h, colour) {
    g.fillStyle = colour;
    g.fillRect(
        Math.round(x * ART),
        Math.round(y * ART),
        Math.round(w * ART),
        Math.round(h * ART),
    );
}

function framed(x, y, w, h, colour) {
    box(x - 2, y - 2, w + 4, h + 4, INK);
    box(x, y, w, h, colour);
}

function put(name, x, y, k = 1) {
    const image = images[name];
    g.drawImage(image, x * ART, y * ART, image.width * k * ART, image.height * k * ART);
}

/** With its feet at y. */
const stand = (name, x, y, k) => put(name, x, y - images[name].height * k, k);

/** Only the outline of a sprite, filled in. */
function outline(name, x, y, k, colour) {
    const image = images[name];
    const cut = canvas(image.width, image.height);
    const c = cut.getContext("2d");
    c.drawImage(image, 0, 0);
    c.globalCompositeOperation = "source-in";
    c.fillStyle = colour;
    c.fillRect(0, 0, cut.width, cut.height);
    g.drawImage(cut, x * ART, y * ART, cut.width * k * ART, cut.height * k * ART);
}

function canvas(width, height) {
    const made = document.createElement("canvas");
    made.width = width;
    made.height = height;
    return made;
}

const letter = (char) => LETTERS[char] || LETTERS["?"];
const wide = (words) => [...words].reduce((sum, char) => sum + letter(char)[0], 0);

/** The largest size, up to k, at which the words fit in a width. */
function fit(words, width, k) {
    while (k > 3 && wide(words) * k > width * ART) {
        k--;
    }
    return k;
}

/** Every pixel of some words: draw is given its place, column and row. */
function eachPixel(words, x, y, k, draw) {
    const top = Math.round(y * ART);
    let left = Math.round(x * ART);
    let column = 0;
    for (const char of words) {
        const [width, ...rows] = letter(char);
        rows.forEach((bits, row) => {
            for (let i = 0; i < width; i++) {
                if ((bits >> i) & 1) {
                    draw(left + i * k, top + row * k, column + i, row);
                }
            }
        });
        left += width * k;
        column += width;
    }
}

function text(words, x, y, k, colour, align = "left") {
    const width = (wide(words) * k) / ART;
    x -= align === "centre" ? width / 2 : align === "right" ? width : 0;
    g.fillStyle = colour;
    eachPixel(words, x, y, k, (px, py) => g.fillRect(px, py, k, k));
}

const AROUND = [
    [-1, -1], [0, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [0, 1], [1, 1],
    [-1, 2], [0, 2], [1, 2], [0, 3], [-1, 3], [1, 3],
]; // prettier-ignore

/** Outlined, and heavier underneath. */
function edge(words, x, y, k) {
    for (const [right, down] of AROUND) {
        text(words, x + right, y + down, k, INK);
    }
}

/** Two colours, one above the other, as on the logo. */
function title(words, x, y, k, above, below) {
    edge(words, x, y, k);
    text(words, x, y, k, above);
    clipped(0, y + (5 * k) / ART, WIDTH, (9 * k) / ART, () => text(words, x, y, k, below));
}

/** Shaded from the top down, and centred on x. */
function metal(words, x, y, k, shades) {
    const shiny = shades === METAL[CONSULTANT];
    x -= (wide(words) * k) / (2 * ART);
    if (shades === PALE_GOLD) {
        for (let right = -2; right < 3; right++) {
            for (let down = -2; down < 4; down++) {
                text(words, x + right, y + down, k, INK);
            }
        }
    }
    edge(words, x, y, k);
    eachPixel(words, x, y, k, (px, py, column, row) => {
        const glint = (column + row) % 23;
        const shade = Math.min(shades.length - 1, Math.floor((row * shades.length) / 10));
        g.fillStyle = shiny && (glint < 2 || glint === 3) ? "#ffffff" : shades[shade];
        g.fillRect(px, py, k, k);
    });
}

// Moving things
//////////////////////////////////////////////////////////////////////

function kept(draw) {
    g.save();
    draw();
    g.restore();
}

function clipped(x, y, w, h, draw) {
    kept(() => {
        g.beginPath();
        g.rect(Math.round(x * ART), Math.round(y * ART), Math.round(w * ART), Math.round(h * ART));
        g.clip();
        draw();
    });
}

function slide(right, down, draw) {
    kept(() => {
        g.translate(Math.round(right) * ART, Math.round(down) * ART);
        draw();
    });
}

const flat = canvas(WIDTH * ART, HEIGHT * ART);

/** Turned or resized about a point. It's drawn flat first, or gaps would show
 * between its pixels. */
function turn(x, y, { sx = 1, sy = sx, angle = 0, down = 0, opacity = 1 }, draw) {
    if (sx === 1 && sy === 1 && !angle && !down && opacity === 1) {
        draw();
        return;
    }
    if (opacity <= 0 || !sx || !sy) {
        return;
    }
    const main = g;
    g = flat.getContext("2d");
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, flat.width, flat.height);
    g.imageSmoothingEnabled = false;
    draw();
    g = main;
    kept(() => {
        g.globalAlpha = opacity;
        g.translate(x * ART, (y + down) * ART);
        g.rotate(angle);
        g.scale(sx, sy);
        g.drawImage(flat, -x * ART, -y * ART);
    });
}

/** A badge on its lanyard. */
const hang = (name, x, y, k, how, draw = () => put(name, x, y, k)) =>
    turn(x + (images[name].width * k) / 2, y, how, draw);

function mystery(name, x, y, k) {
    const { width, height } = images[name];
    outline(name, x, y, k, "#3a3552");
    text("?", x + (width * k) / 2, y + height * k * 0.42, k * 4.5, GOLD, "centre");
}

/** Lands from close to the eye, like the stamp on the handover sheet. */
function slam(at, x, y, draw) {
    const p = part(at, 220);
    if (p) {
        turn(x, y, { sx: p < 1 ? 2.4 - 1.4 * p : 1, opacity: Math.min(1, p + 0.15) }, draw);
    }
}

/** The whole picture jolts as something lands. */
function shake(...hits) {
    for (const at of hits) {
        const p = part(at, 260);
        if (p > 0 && p < 1) {
            const far = (1 - p) * 3;
            g.translate(
                Math.round(Math.sin(p * 22) * far) * ART,
                Math.round(Math.cos(p * 25) * far) * ART,
            );
        }
    }
}

function flash(at, colour = "#fff6dc", strength = 0.45, length = 320) {
    const p = part(at, length);
    if (p > 0 && p < 1) {
        faded(strength * (1 - p), () => box(0, 0, WIDTH, 340, colour));
    }
}

function faded(opacity, draw) {
    g.globalAlpha = opacity;
    draw();
    g.globalAlpha = 1;
}

/** Letters fall in one at a time. */
function falling(words, x, y, k, at, gap, draw) {
    if (part(at + gap * words.length, 300) === 1) {
        draw(words, x);
        return;
    }
    let left = x - (wide(words) * k) / (2 * ART);
    [...words].forEach((char, i) => {
        const width = (wide(char) * k) / ART;
        const p = part(at + i * gap, 300);
        const middle = left + width / 2;
        if (p) {
            slide(0, (bounce(p) - 1) * 90, () => draw(char, middle));
        }
        left += width;
    });
}

/** The same numbers each time, so that a picture always comes out the same. */
function numbers(seed) {
    return () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
}

function confetti(count, seed, y, height, long, short) {
    const next = numbers(seed);
    for (let i = 0; i < count; i++) {
        const left = Math.floor(next() * (WIDTH - long));
        const top = Math.floor(y + next() * height);
        const lying = next() < 0.5;
        const colour = CONFETTI[Math.floor(next() * 6)];
        box(left, top, lying ? long : short, lying ? short : long, colour);
    }
}

function fallingConfetti(seed, since) {
    const next = numbers(seed);
    for (let i = 0; i < 70; i++) {
        const x = next() * 266;
        const above = next() * 260;
        const speed = 0.05 + next() * 0.05;
        const colour = CONFETTI[Math.floor(next() * 6)];
        const lying = next() < 0.5;
        const y = since * speed * 1.6 - above;
        if (y > -6) {
            const left = Math.floor(x + Math.sin(time / 300 + i) * 4);
            box(left, Math.floor(y % 250), lying ? 6 : 4, lying ? 4 : 6, colour);
        }
    }
}

// The corridor
//////////////////////////////////////////////////////////////////////

const MIDDLE = WIDTH / 2;
const EYE = 112; // the height of the far end

function drawCorridor() {
    const [wall, end, ceiling, floor] = night
        ? ["#24344a", "#2b3e56", "#16202e", "#141c2a"]
        : ["#dcedea", "#e9f5f3", "#f4fafa", "#b9c5cd"];
    // things get larger as they come nearer
    const near = (i) => 1 + i * i * 0.115;
    box(0, 0, WIDTH, SCENE, wall);
    for (let y = 0; y < SCENE; y += 2) {
        const below = y - EYE;
        if (below < -38) {
            const half = 40 * (-below / 38);
            box(MIDDLE - half, y, half * 2, 2, ceiling);
        } else if (below > 52) {
            const half = 40 * (below / 52);
            box(MIDDLE - half, y, half * 2, 2, floor);
        }
    }
    box(MIDDLE - 40, EYE - 38, 80, 90, end);
    for (let i = 0; i < 4; i++) {
        const lit = night ? (i % 2 ? "#ffe9a8" : "#4a5368") : "#ffffff";
        for (let y = EYE - 38 * near(i + 0.8); y < EYE - 38 * near(i + 0.35); y += 2) {
            const k = (EYE - y) / 38;
            box(MIDDLE - 11 * k, y, 22 * k, 2, lit);
        }
    }
    for (let i = 0; i < 5; i++) {
        const half = 40 * near(i + 0.5);
        box(MIDDLE - half, EYE + 52 * near(i + 0.5), half * 2, 1, night ? "#1f2a3e" : "#a5b2bc");
    }
    for (const right of [false, true]) {
        const at = (x) => (right ? MIDDLE + x : MIDDLE - x - 2);
        for (const [from, to] of [[1.2, 2.2], [3, 4.2]]) {
            const a = 40 * near(from);
            const b = 40 * near(to);
            for (let x = a; x < b; x += 2) {
                const k = x / 40;
                const top = EYE - 22 * k;
                box(at(x), top, 2, 74 * k, night ? "#3d5a63" : "#8fc0b8");
                if (x < a + 2 || x >= b - 2) {
                    box(at(x), top, 2, 74 * k, night ? "#5c7f86" : "#6a9a92");
                } else if (x > a + (b - a) * 0.25 && x < a + (b - a) * 0.7) {
                    box(at(x), EYE - 13 * k, 2, 18 * k, night ? "#f5cf7a" : "#d6eef6");
                }
            }
        }
        for (let x = 42; x < 136; x += 2) {
            const k = x / 40;
            box(at(x), EYE + 22 * k, 2, Math.max(1, 2.5 * k), night ? "#5c6f8a" : "#a9b6c2");
        }
    }
    put("exit", MIDDLE - 34, EYE + 52 - 112 * 0.93, 2);
    if (night) {
        for (let i = 0; i < 120; i += 4) {
            const width = 30 + (90 * i) / 120;
            faded(0.07 * (1 - (i / 120) * 0.6), () =>
                box(Math.round(MIDDLE - width / 2), EYE + 52 + i, Math.round(width), 4, "#ffe9a8"),
            );
        }
    }
}

let empty; // the corridor is the same in every frame

function corridor(wash) {
    if (!empty) {
        empty = canvas(WIDTH * ART, 1160);
        const main = g;
        g = empty.getContext("2d");
        g.imageSmoothingEnabled = false;
        drawCorridor();
        g = main;
    }
    g.drawImage(empty, 0, 0);
    faded(wash * 0.6, () => box(0, 0, WIDTH, SCENE, night ? "#1c2438" : "#e4f1ef"));
}

function glow(x, y, colour, strength) {
    const pulse = still() ? 1 : 1 + 0.18 * Math.sin(time / 420);
    for (const radius of [118, 94, 70]) {
        faded((night ? strength * 0.7 : strength) * pulse, () => {
            for (let down = -radius; down < radius; down += 3) {
                const half = Math.round(Math.sqrt(radius ** 2 - (down + 1.5) ** 2) / 3) * 3;
                box(x - half, y + down, half * 2, 3, night ? "#8ea2ea" : colour);
            }
        });
    }
}

/** A colour that fades out on the way down. */
function shadeDown(colour, strength, to) {
    for (let i = 0; i < 12; i++) {
        faded(strength * (1 - i / 12), () => box(0, (to * i) / 12, WIDTH, to / 12, colour));
    }
}

function darkCorners(strength) {
    for (let i = 1; i <= 4; i++) {
        faded(strength, () => {
            box(0, 0, i * 8, SCENE, "#14122a");
            box(WIDTH - i * 8, 0, i * 8, SCENE, "#14122a");
        });
    }
}

// Paper, stamps and ribbons
//////////////////////////////////////////////////////////////////////

/** A tilted label with a border, centred on a point. Its insides are drawn from
 * there too. Sizes here are in picture pixels. */
function tilted(x, y, angle, width, height, border, colour, draw) {
    kept(() => {
        g.translate(x * ART, y * ART);
        g.rotate(angle);
        g.fillStyle = colour;
        g.fillRect(-width / 2, -height / 2, width, height);
        g.fillStyle = PAPER;
        g.fillRect(
            border - width / 2,
            border - height / 2,
            width - 2 * border,
            height - 2 * border,
        );
        draw();
    });
}

function wardClear(x, y, k) {
    const red = "#c8403c";
    const height = 10 * k + 56;
    tilted(x, y, 0.12, wide("WARD CLEAR") * k + 56, height, 12, red, () =>
        text("WARD CLEAR", 0, 7 - height / 8, k, red, "centre"),
    );
}

/** NEW RANK, FROM MONDAY: large enough to hide a badge's name and photo. */
function cover(x, y, day, colour) {
    const width = Math.max(wide(day), wide("MONDAY")) * 14 + 72;
    const height = 512;
    kept(() => {
        g.translate(x * ART, y * ART);
        g.rotate(0.09);
        g.fillStyle = "#00000030";
        g.fillRect(12 - width / 2, 16 - height / 2, width, height);
    });
    tilted(x, y, 0.09, width, height, 16, colour, () => {
        g.fillStyle = colour;
        g.fillRect(-width / 2, -height / 2, width, 124);
        text("NEW RANK", 0, 5 - height / 8, 9, PAPER, "centre");
        text("FROM", 0, -28, 14, colour, "centre");
        text(day, 0, 15, 14, colour, "centre");
    });
}

/** Gold, or grey when there's nothing to celebrate. */
function ribbon(words, rank, proud) {
    const y = 220;
    const [tail, main, light, dark] = proud
        ? ["#c79a2c", "#f4c65a", "#ffe39a", "#d9a53a"]
        : ["#77728a", "#c9c5d4", "#e2dfe9", "#a5a0b5"];
    for (const x of [0, 246]) {
        box(x, y + 8, 24, 30, INK);
    }
    box(0, y + 10, 22, 26, tail);
    box(248, y + 10, 22, 26, tail);
    framed(16, y, 238, 32, main);
    box(16, y, 238, 3, light);
    box(16, y + 29, 238, 3, dark);
    const k = fit(words, 224, 10);
    const shades = rank === CONSULTANT ? PALE_GOLD : METAL[rank];
    metal(words, MIDDLE, y + 16 - k * 1.25, k, shades);
}

function unrollRibbon(rank, name, proud) {
    const p = part(2850, 320);
    if (p) {
        turn(MIDDLE, 236, { sx: bounce(p), sy: 1 }, () =>
            ribbon(`TO ${name.toUpperCase()}`, rank, proud),
        );
    }
}

/** The line that slides out from under the ribbon. */
function under(at, words, colour) {
    if (time > at) {
        clipped(0, 254, WIDTH, 60, () =>
            slide(0, (easeOut(part(at, 250)) - 1) * 20, () => {
                box(16, 254, 238, 18, INK);
                text(words, MIDDLE, 258, fit(words, 230, 4), colour, "centre");
            }),
        );
    }
}

/** The logo, with a heartbeat running through the name. */
function foot(date) {
    box(0, SCENE, WIDTH, 52, "#1a1c2e");
    for (let i = 0; i < 68; i++) {
        box(i * 4, SCENE, 2, 2, "#e3ec45");
        box(i * 4 + 2, SCENE + 2, 2, 2, "#e3ec45");
    }
    const k = 11;
    const gap = 30;
    const [ward, round] = [(wide("WARD") * k) / ART, (wide("ROUND") * k) / ART];
    const left = (WIDTH - ward - round - gap) / 2;
    const from = left + ward - 1;
    const lines = [
        [[0, 0], [left - 3, 0]],
        [
            [from, 0], [from + 7, 0], [from + 10, 5], [from + 15, -13],
            [from + 20, 9], [from + 23, 0], [from + gap - 2, 0],
        ],
        [[left + ward + gap + round, 0], [WIDTH, 0]],
    ]; // prettier-ignore
    g.lineJoin = "miter";
    for (const [colour, width] of [["#7dffa855", 22], ["#7dffa8", 8]]) {
        g.strokeStyle = colour;
        g.lineWidth = width;
        for (const line of lines) {
            g.beginPath();
            line.forEach(([x, y]) => g.lineTo(x * ART, (306 + y) * ART));
            g.stroke();
        }
    }
    title("WARD", left, 292, k, "#ffffff", "#e3ec45");
    title("ROUND", left + ward + gap, 292, k, "#ffffff", "#e3ec45");
    text(date, 8, 324.75, 4, "#f4f1e8");
    text("free Anki add-on", 262, 326, 3, "#9a9cb8", "right");
}

// The four pictures
//////////////////////////////////////////////////////////////////////

const BADGE_X = 138;
const BADGE_Y = 34;

const PICTURES = {
    /** The handover sheet. It's only ever a picture, so nothing moves. */
    clear(v) {
        corridor(0.42);
        glow(118, 112, "#fff3c4", 0.16);
        darkCorners(0.05);
        if (v.confetti) {
            confetti(30, 5, 0, 150, 3, 2);
        }
        box(15, 26, 207, 189, "#00000030");
        framed(12, 22, 204, 186, "#c99a64");
        box(20, 31, 188, 169, PAPER);
        framed(62, 15, 60, 15, "#a8b0bf");
        text("Handover", 28, 48, 6, INK);
        const large = fit(v.patients, 120, 18);
        const right = 28 + (wide(v.patients) * large) / ART + 5;
        const cards = `(${v.cards} card${v.cards === "1" ? "" : "s"})`;
        text(v.patients, 28, 71, large, INK);
        text(v.patients === "1" ? "patient" : "patients", right, 84, 5, INK);
        text(cards, right, 99, fit(cards, 206 - right, 5), GREY);
        const rows = [
            [v.right, "right first time"],
            [v.streak, v.streak === "1" ? "day in a row" : "days in a row"],
        ];
        rows.forEach(([number, words], i) => {
            const y = 134 + i * 37;
            box(28, y - 9, 172, 1, "#e2d8c4");
            text(number, 28, y, 9, INK);
            text(words, 28 + (wide(number) * 9) / ART + 5, y + 11.5, 4, GREY);
        });
        wardClear(185, 37, 8);
        stand(`doc${v.rank}${v.sex}`, 204, 282, 3);
    },

    /** Promoted, but not until Monday: a badge you can't make out, and then the
     * stamp that hides it. */
    coming(v) {
        shake(1700);
        corridor(0.5);
        glow(MIDDLE, 104, "#fff3c4", 0.2);
        darkCorners(0.05);
        const card = `card${v.rank}${v.sex}`;
        if (time < 1700) {
            const down = (bounce(part(0, 600)) - 1) * 220;
            hang(card, 75, 8, 4, { down, angle: swing(time > 700 ? 2.4 : 1) }, () =>
                mystery(card, 75, 8, 4),
            );
        } else {
            hang(card, 75, 8, 4, { angle: swing(0.5) });
        }
        slam(1500, MIDDLE, 72, () => cover(MIDDLE, 116, v.day, PLAIN[v.rank]));
        flash(1720);
        slide(0, (1 - easeOut(part(2050, 350))) * 90, () => {
            framed(14, 204, 186, 76, PAPER);
            text("Now", 22, 209, 4, GREY);
            text(v.beforeName, 56, 208, 5, GREY);
            if (time > 2500) {
                text("Next", 22, 229, 4, INK);
            }
            const k = fit(v.name, 138, 8);
            turn(56, 234, { sx: bounce(part(2600, 260)) }, () =>
                text(v.name, 56, 234 - k * 1.25, k, PLAIN[v.rank]),
            );
            box(22, 248, 170, 1, "#e2d8c4");
            if (time > 2950) {
                text(`${v.cleared} of 14 days cleared`, 22, 252, 4, INK);
                text(v.seen, 22, 265, fit(v.seen, 172, 4), GREY);
            }
        });
        const hopping = !still() && time >= 2600;
        const hop = Math.abs(Math.sin((time - 2600) / 190)) * 8 * (1 - part(2600, 1200));
        slide(0, hopping ? -hop : 0, () => stand(`doc${v.before}${v.sex}`, 214, 282, 2));
    },

    /** The old badge spins into the new one, and the uniform changes with it. */
    up(v) {
        const [old, now] = [v.before + v.sex, v.rank + v.sex];
        const changed = time >= 1900;
        const seed = v.rank * 99 + 7;
        shake(2300, 3080);
        corridor(0.42);
        const strength = v.rank === CONSULTANT ? 0.12 : 0.28;
        shadeDown(METAL[v.rank][2], strength * easeOut(part(1500, 500)), 150);
        glow(196, 128, "#fff0b0", 0.22 * easeOut(part(1500, 500)));
        darkCorners(0.05);
        if (v.confetti && still()) {
            confetti(60, seed, 56, 170, 6, 4);
        } else if (v.confetti && time > 1900) {
            fallingConfetti(seed, time - 1900);
        }
        if (changed) {
            const angle = swing(0.6 * (1 - part(1900, 2500)));
            const sx = still() ? 1 : bounce(part(1900, 300));
            hang(`card${now}`, BADGE_X, BADGE_Y, 4, { sx, sy: 1, angle });
        } else {
            const p = part(1300, 600);
            const sx = time < 1300 ? 1 : Math.max(0.04, Math.abs(Math.cos(p * Math.PI * 2.5)));
            const angle = time < 700 ? swing() : Math.sin(time / 45) * 0.05 * part(700, 600);
            hang(`card${p > 0.4 ? now : old}`, BADGE_X, BADGE_Y, 4, { sx, sy: 1, angle });
        }
        falling("PROMOTED", MIDDLE, 8, 16, 2000, 70, (words, x) =>
            metal(words, x, 8, 16, METAL[v.rank]),
        );
        if (time < 900) {
            stand(`doc${old}`, 34, 246, 4);
        } else if (!changed) {
            // flickers between the two, faster and faster
            const which = Math.floor(time / (170 - 90 * part(900, 1000))) % 2 ? old : now;
            outline(`doc${which}`, 34, 246 - images[`doc${which}`].height * 4, 4, "#fffbe6");
        } else if (time < 2300) {
            stand(`doc${now}`, 34, 246, 4);
        } else {
            const hand = !still() && Math.floor(time / 280) % 2 ? 0 : 1;
            stand(`wave${hand}_${now}`, 14, 246, 4);
        }
        if (time > 2300) {
            const sparks = [[122, 60, 2], [248, 58, 2], [4, 118, 2], [246, 200, 2], [112, 196, 1]];
            sparks.forEach(([x, y, k], i) => {
                if (still() || Math.sin(time / 210 + i * 1.7) > -0.35) {
                    put("spark", x, y, k);
                }
            });
        }
        flash(1880);
        unrollRibbon(v.rank, v.name, true);
        const words = `${v.cleared} of 14 days, ${v.seen}`;
        under(3200, words, METAL[v.rank][v.rank === CONSULTANT ? 1 : 0]);
    },

    /** The badge drops off its clip, and the one below takes its place. */
    down(v) {
        const [old, now] = [v.before + v.sex, v.rank + v.sex];
        shake(1950, 2560);
        corridor(0.42);
        const dark = 0.78 * easeOut(part(400, 1000));
        shadeDown(night ? "#0a0a18" : "#2a2540", dark, 230);
        darkCorners(0.1);
        const since = time - 1000;
        if (since < 0) {
            const angle = swing(1 + part(500, 500) * 2);
            hang(`card${old}`, BADGE_X, BADGE_Y, 4, { angle });
        } else if (since < 700) {
            const how = { angle: since * 0.0009, down: since ** 2 * 0.0009 };
            hang(`card${old}`, BADGE_X, BADGE_Y, 4, how);
        }
        const p = part(1650, 300);
        if (p) {
            slide(0, -(1 - p * p) * 240, () => put(`card${now}`, BADGE_X, BADGE_Y, 4));
        }
        slam(2360, MIDDLE, 30, () => metal("DEMOTED", MIDDLE, 8, 16, RED));
        flash(2580, "#ffffff", 0.2, 200);
        if (time < 1200) {
            stand(`doc${old}`, 34, 246, 4);
        } else if (time < 1700) {
            const which = Math.floor(time / 100) % 2 ? old : now;
            const colour = night ? "#6d6888" : "#2b2640";
            outline(`doc${which}`, 34, 246 - images[`doc${which}`].height * 4, 4, colour);
        } else {
            stand("sad", 34, 246, 4);
        }
        const tear = (time - 3300) % 2200;
        if (!still() && time > 3300 && tear < 520) {
            box(78, 114 + tear ** 2 * 0.0005, 4, 6, "#6eb4eb");
        }
        unrollRibbon(v.rank, v.name, false);
        // unless more days have turned up since
        const needs = v.cleared < v.needed ? `, ${v.beforeName} needs ${v.needed}` : "";
        under(3150, `${v.cleared} of 14 days${needs}`, "#ffc4bd");
    },
};
// How long each one plays for before there's a choice of what to do
const LASTS = { clear: 0, coming: 3300, up: 3700, down: 3700 };

function paint(canvas, v, at) {
    time = at;
    canvas.height = (still() ? HEIGHT : SCENE) * ART; // which wipes it too
    g = canvas.getContext("2d");
    g.imageSmoothingEnabled = false;
    kept(() => PICTURES[v.kind](v));
    if (still()) {
        foot(v.date);
    }
}

// Loading
//////////////////////////////////////////////////////////////////////

/** The same doctor with eyes lowered, head hung a little, and a tear. */
function sadden(doctor) {
    const sad = canvas(doctor.width, doctor.height);
    const c = sad.getContext("2d");
    const dot = (x, y, colour) => {
        c.fillStyle = colour;
        c.fillRect(x, y, 1, 1);
    };
    c.drawImage(doctor, 0, 0);
    for (const x of [6, 7, 10, 11]) {
        dot(x, 8, "#dda67e");
        dot(x, 9, "#4a4458");
    }
    dot(8, 11, "#9e5850");
    dot(9, 11, "#9e5850");
    dot(11, 10, "#6eb4eb");
    dot(11, 11, "#6eb4eb");
    const head = canvas(doctor.width, 13);
    head.getContext("2d").drawImage(sad, 0, 0);
    c.clearRect(0, 0, doctor.width, 13);
    c.drawImage(head, 0, 1);
    return sad;
}

async function load(art, v) {
    const names = ["exit", "spark"];
    for (const who of [v.rank + v.sex, v.before + v.sex]) {
        names.push(`doc${who}`, `card${who}`, `wave0_${who}`, `wave1_${who}`);
    }
    await Promise.all(
        names.map(async (name) => {
            const image = new Image();
            image.src = `${art}/${name}.png`;
            await image.decode();
            images[name] = image;
        }),
    );
    images.sad = sadden(images[`doc${v.rank}${v.sex}`]);
}

// The window
//////////////////////////////////////////////////////////////////////

/** Plays v, or goes straight to the picture to share if it doesn't move. */
async function show(art, v) {
    const screen = document.getElementById("picture");
    const buttons = document.getElementById("buttons");
    let frame = 0;
    night = v.night;
    await load(art, v);

    function choose(...choices) {
        buttons.replaceChildren(
            ...choices.map(([words, act]) => {
                const button = document.createElement("button");
                button.textContent = words;
                button.onclick = act;
                return button;
            }),
        );
        buttons.firstChild?.focus();
    }

    function share() {
        cancelAnimationFrame(frame);
        paint(screen, v, END);
        const send = (what) => () => pycmd(`${what}:${screen.toDataURL("image/png")}`);
        choose(["Save", send("save")], ["Copy", send("copy")], ["Done", () => pycmd("done")]);
        pycmd("ready");
    }

    function play() {
        let began;
        let chosen = false;
        choose();
        const next = (now) => {
            began ??= now;
            // without movement, begin at the end
            const at = now - began + (v.moving ? 1 : LASTS[v.kind] + 4000);
            paint(screen, v, at);
            if (!chosen && at > LASTS[v.kind]) {
                chosen = true;
                const again = v.moving ? [["Play again", play]] : [];
                choose(["Share", share], ...again, ["Done", () => pycmd("done")]);
                pycmd("played");
            }
            if (v.moving) {
                frame = requestAnimationFrame(next);
            }
        };
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(next);
    }

    if (v.kind === "clear") {
        share();
    } else {
        play();
    }
}
