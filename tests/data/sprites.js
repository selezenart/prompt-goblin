// Goblin sprites: 16x16 rect tables [x, y, w, h, fill]. Plain script, no modules.
(function (root) {
  var INK = '#1b1424', WHITE = '#ffffff', MUTE = '#b9a9c6';
  var fixed = [
    [0, 5, 3, 2, '#8fd14f'], [13, 5, 3, 2, '#8fd14f'],
    [1, 4, 2, 1, '#8fd14f'], [13, 4, 2, 1, '#8fd14f'],
    [3, 3, 10, 10, '#a6e25b'],
    [3, 12, 10, 1, '#6aa33a'],
    [4, 3, 8, 1, '#c6f04a'],
    [4, 13, 8, 3, '#5b3f7a']
  ];
  var sprites = {
    ok: [[5, 6, 2, 2, INK], [9, 6, 2, 2, INK], [7, 10, 2, 1, INK]],
    happy: [[5, 7, 2, 1, INK], [9, 7, 2, 1, INK], [6, 10, 4, 1, INK], [5, 9, 1, 1, INK], [10, 9, 1, 1, INK]],
    sad: [[5, 7, 2, 1, INK], [9, 7, 2, 1, INK], [5, 8, 1, 2, '#7fd4ff'],
      [6, 10, 4, 1, INK], [5, 11, 1, 1, INK], [10, 11, 1, 1, INK]],
    panic: [[4, 5, 3, 3, WHITE], [9, 5, 3, 3, WHITE], [5, 6, 1, 1, INK], [10, 6, 1, 1, INK], [6, 10, 4, 2, INK]],
    sleepy: [[5, 7, 2, 1, INK], [9, 7, 2, 1, INK], [7, 10, 2, 1, INK],
      [13, 0, 2, 1, MUTE], [14, 1, 1, 1, MUTE], [14, 2, 2, 1, MUTE]],
    love: [[5, 6, 2, 2, '#ff5d73'], [9, 6, 2, 2, '#ff5d73'], [7, 10, 2, 1, INK], [7, 9, 1, 1, INK]],
    snort: [[6, 7, 1, 1, INK], [9, 5, 3, 3, WHITE], [10, 6, 1, 1, INK], [7, 10, 2, 1, INK],
      [13, 9, 1, 1, MUTE], [14, 8, 1, 1, MUTE]]
  };
  var out = { sprites: {}, fallback: 'ok' };
  Object.keys(sprites).forEach(function (k) { out.sprites[k] = { fixed: fixed, face: sprites[k] }; });
  root.GOBLIN_SPRITES = out;
  if (typeof module !== 'undefined' && module.exports) module.exports = out;
})(typeof window !== 'undefined' ? window : globalThis);
