// The little robot, drawn from a bitmap so it stays crisp at any size and needs no image file.
const BITMAP = [
  "....X....",
  "....X....",
  ".XXXXXXX.",
  "XXXXXXXXX",
  "XX..X..XX",
  "XXXXXXXXX",
  "XXX...XXX",
  ".XXXXXXX.",
  "..X...X..",
];

export function pixelBot() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${BITMAP[0].length} ${BITMAP.length}`);
  svg.setAttribute("class", "pixel-bot");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("shape-rendering", "crispEdges");
  BITMAP.forEach((row, y) => {
    [...row].forEach((cell, x) => {
      if (cell !== "X") return;
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("x", x);
      rect.setAttribute("y", y);
      rect.setAttribute("width", 1);
      rect.setAttribute("height", 1);
      rect.setAttribute("fill", "currentColor");
      svg.append(rect);
    });
  });
  return svg;
}
