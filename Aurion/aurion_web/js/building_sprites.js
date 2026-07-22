"use strict";
/* v720 — stylized isometric building sprites (owner-approved reference style).
   Warm palette, thin dark outline, hip roofs, flag on the town hall. Inline
   SVG: deterministic, scalable, no binary assets. Phase 1 covers the three
   key buildings (hq / warehouse / barracks); the rest keep the older art
   until the look is approved and phase 2 lands.

   Palette (reference sample):
     grass #8cb84e/#7ea840 · outline #5a4327
     wood walls #bd8a52/#996b3b · stone #bcb4a2/#968f7d · hall beams #cba06a/#a97f4c
     red roof #c85a37/#a5431f · wood roof #9a6238/#7d4d2a · flag #cc4433 */

const BUILDING_SPRITES_V1 = {
  hq: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="84" rx="32" ry="8" fill="rgba(40,26,10,.30)"/>
    <polygon points="48,58 86,74 48,90 10,74" fill="#8cb84e" stroke="#5a4327" stroke-width="1"/>
    <polygon points="48,63 78,76 48,89 18,76" fill="#7ea840"/>
    <polygon points="19,45 48,58 48,86 19,73" fill="#a97f4c" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,58 77,45 77,73 48,86" fill="#cba06a" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M25 50 L25 76 M33 53.5 L33 80 M41 57 L41 83" stroke="#7d5a33" stroke-width="1.7"/>
    <path d="M55 83 L55 55 M63 79.5 L63 51.5 M71 76 L71 48" stroke="#a97f4c" stroke-width="1.7"/>
    <path d="M52 66 L60 62.5 L60 80 L52 83.5 Z" fill="#6b4f2a" stroke="#5a4327" stroke-width="1.1"/>
    <circle cx="58.4" cy="72.5" r="0.9" fill="#c9a86b"/>
    <polygon points="48,18 14,47 48,61" fill="#a5431f" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,18 82,47 48,61" fill="#c85a37" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M48 22 L78 47.5" stroke="#e0764a" stroke-width="1.4" opacity=".8"/>
    <path d="M48 30 L70 48.5" stroke="#a5431f" stroke-width="1" opacity=".55"/>
    <line x1="48" y1="18" x2="48" y2="4" stroke="#5a4327" stroke-width="1.8"/>
    <polygon points="48,5 67,9.5 48,14" fill="#cc4433" stroke="#5a4327" stroke-width="1"/>
  </svg>`,
  warehouse: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="84" rx="32" ry="8" fill="rgba(40,26,10,.30)"/>
    <polygon points="48,58 86,74 48,90 10,74" fill="#8cb84e" stroke="#5a4327" stroke-width="1"/>
    <polygon points="48,63 78,76 48,89 18,76" fill="#7ea840"/>
    <polygon points="19,47 48,60 48,86 19,73" fill="#996b3b" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,60 77,47 77,73 48,86" fill="#bd8a52" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M19 55 L48 68 M19 63 L48 76" stroke="#7d5333" stroke-width="1.1" opacity=".8"/>
    <path d="M48 68 L77 55 M48 76 L77 63" stroke="#996b3b" stroke-width="1.1" opacity=".8"/>
    <polygon points="48,24 15,49 48,62" fill="#7d4d2a" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,24 81,49 48,62" fill="#9a6238" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M48 28 L76 49.5" stroke="#b07a48" stroke-width="1.3" opacity=".85"/>
    <path d="M48 36 L68 51" stroke="#7d4d2a" stroke-width="1" opacity=".6"/>
    <path d="M50 63 L58 59.5 L58 74 L50 77.5 Z" fill="#6b4f2a" stroke="#5a4327" stroke-width="1"/>
    <g stroke="#5a4327" stroke-width="1.1">
      <polygon points="26,72 34,75.5 34,84 26,80.5" fill="#bd8a52"/>
      <polygon points="26,72 34,75.5 40,73 32,69.5" fill="#cba06a"/>
      <polygon points="34,75.5 40,73 40,81.5 34,84" fill="#996b3b"/>
      <polygon points="33,64 40,67 40,74 33,71" fill="#bd8a52"/>
      <polygon points="33,64 40,67 45,65 38,62" fill="#cba06a"/>
      <polygon points="40,67 45,65 45,72 40,74" fill="#996b3b"/>
    </g>
  </svg>`,
  barracks: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="84" rx="32" ry="8" fill="rgba(40,26,10,.30)"/>
    <polygon points="48,58 86,74 48,90 10,74" fill="#8cb84e" stroke="#5a4327" stroke-width="1"/>
    <polygon points="48,63 78,76 48,89 18,76" fill="#7ea840"/>
    <polygon points="19,46 48,59 48,86 19,73" fill="#968f7d" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,59 77,46 77,73 48,86" fill="#bcb4a2" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M19 54 L48 67 M19 62 L48 75 M28 49.5 L28 77.5 M38 54 L38 82" stroke="#7c766a" stroke-width="1" opacity=".8"/>
    <path d="M48 67 L77 54 M48 75 L77 62 M58 82 L58 54.5 M68 78 L68 50" stroke="#968f7d" stroke-width="1" opacity=".8"/>
    <polygon points="48,22 15,48 48,61" fill="#a5431f" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,22 81,48 48,61" fill="#c85a37" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M48 26 L77 48.5" stroke="#e0764a" stroke-width="1.3" opacity=".8"/>
    <path d="M51 62.5 L59 59 L59 76 L51 79.5 Z" fill="#6b4f2a" stroke="#5a4327" stroke-width="1"/>
    <path d="M64 58 h9 v12 l-4.5,3 l-4.5,-3 Z" fill="#cc4433" stroke="#5a4327" stroke-width="1.1"/>
    <path d="M68.5 60 v9" stroke="#f0e6cc" stroke-width="1.2"/>
    <g stroke="#5a4327" stroke-width="1.6">
      <line x1="24" y1="52" x2="34" y2="78"/>
      <line x1="34" y1="52" x2="24" y2="78"/>
    </g>
    <polygon points="24,52 21.5,47 26.5,48.5" fill="#968f7d" stroke="#5a4327" stroke-width="1"/>
    <polygon points="34,52 31.5,47 36.5,48.5" fill="#968f7d" stroke="#5a4327" stroke-width="1"/>
  </svg>`,
  workshop: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="84" rx="32" ry="8" fill="rgba(40,26,10,.30)"/>
    <polygon points="48,58 86,74 48,90 10,74" fill="#8cb84e" stroke="#5a4327" stroke-width="1"/>
    <polygon points="48,63 78,76 48,89 18,76" fill="#7ea840"/>
    <polygon points="19,48 48,61 48,86 19,73" fill="#968f7d" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,61 77,48 77,73 48,86" fill="#bcb4a2" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M19 56 L48 69 M48 69 L77 56" stroke="#7c766a" stroke-width="1" opacity=".7"/>
    <polygon points="48,26 16,50 48,63" fill="#7d4d2a" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,26 80,50 48,63" fill="#9a6238" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M48 30 L75 50.5" stroke="#b07a48" stroke-width="1.3" opacity=".85"/>
    <polygon points="62,30 70,36 70,46 62,40" fill="#968f7d" stroke="#5a4327" stroke-width="1.2"/>
    <path d="M63.5 27 q2 -4 0 -7 M67 29 q2.5 -4.5 .5 -8" stroke="#c9c2b2" stroke-width="1.6" fill="none" opacity=".75" stroke-linecap="round"/>
    <path d="M50 65 L60 60.5 L60 76 L50 80.5 Z" fill="#3a2a18" stroke="#5a4327" stroke-width="1.1"/>
    <path d="M52 68 L58 65.3 L58 74 L52 76.7 Z" fill="#e0862e"/>
    <path d="M53.5 70 L56.5 68.6 L56.5 72.5 L53.5 73.9 Z" fill="#f2b25a"/>
    <g stroke="#5a4327" stroke-width="1.1">
      <polygon points="26,70 36,74.5 36,78 26,73.5" fill="#6e685c"/>
      <rect x="29" y="66" width="4" height="6" fill="#7c766a" transform="skewY(12)"/>
    </g>
  </svg>`,
  wall: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="82" rx="34" ry="7" fill="rgba(40,26,10,.30)"/>
    <polygon points="48,62 86,76 48,90 10,76" fill="#8cb84e" stroke="#5a4327" stroke-width="1"/>
    <polygon points="14,58 48,72 48,84 14,70" fill="#968f7d" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="48,72 82,58 82,70 48,84" fill="#bcb4a2" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <polygon points="14,58 48,72 82,58 48,44" fill="#c9c2b2" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M22 61.5 L22 71.5 M31 65 L31 75 M40 68.5 L40 78.5" stroke="#7c766a" stroke-width="1" opacity=".8"/>
    <path d="M56 78.5 L56 68.5 M65 75 L65 65 M74 71.5 L74 61.5" stroke="#968f7d" stroke-width="1" opacity=".8"/>
    <g stroke="#5a4327" stroke-width="1.2" stroke-linejoin="round">
      <polygon points="14,58 22,54.5 30,58 22,61.5" fill="#bcb4a2"/>
      <polygon points="34,66 42,62.5 50,66 42,69.5" fill="#bcb4a2"/>
      <polygon points="54,64 62,60.5 70,64 62,67.5" fill="#c9c2b2"/>
      <polygon points="70,55 78,51.5 84,54.5 76,58" fill="#c9c2b2"/>
    </g>
  </svg>`,
  lumberyard: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="80" rx="34" ry="8" fill="rgba(40,26,10,.25)"/>
    <polygon points="48,50 88,68 48,86 8,68" fill="#8cb84e" stroke="#5a4327" stroke-width="1.2"/>
    <polygon points="48,55 80,69 48,83 16,69" fill="#7ea840"/>
    <g stroke="#5a4327" stroke-width="1.2">
      <path d="M30 62 L58 74 M30 66 L58 78" stroke="#996b3b" stroke-width="6" stroke-linecap="round"/>
      <ellipse cx="30" cy="64" rx="3.2" ry="3.6" fill="#d9b57a"/>
      <ellipse cx="30" cy="64" rx="1.4" ry="1.7" fill="#b08a52" stroke="none"/>
      <path d="M34 55 L60 66.5" stroke="#7d5333" stroke-width="6" stroke-linecap="round"/>
      <ellipse cx="34" cy="55" rx="3.2" ry="3.6" fill="#d9b57a"/>
      <ellipse cx="34" cy="55" rx="1.4" ry="1.7" fill="#b08a52" stroke="none"/>
    </g>
    <ellipse cx="66" cy="56" rx="6" ry="4" fill="#b08a52" stroke="#5a4327" stroke-width="1.2"/>
    <ellipse cx="66" cy="56" rx="3" ry="2" fill="#d9b57a"/>
    <path d="M66 55 L73 44" stroke="#5a4327" stroke-width="1.8"/>
    <polygon points="73,44 79,46.5 75.5,49.5" fill="#968f7d" stroke="#5a4327" stroke-width="1"/>
  </svg>`,
  clay_pit: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="80" rx="34" ry="8" fill="rgba(40,26,10,.25)"/>
    <polygon points="48,50 88,68 48,86 8,68" fill="#8cb84e" stroke="#5a4327" stroke-width="1.2"/>
    <polygon points="48,56 78,69 48,82 18,69" fill="#c0714a" stroke="#5a4327" stroke-width="1.2"/>
    <polygon points="48,61 70,70 48,79 26,70" fill="#a5563a"/>
    <polygon points="48,65 62,70.5 48,76 34,70.5" fill="#8a4530"/>
    <path d="M28 66 q4 2 8 1 M56 75 q5 -1 8 -3" stroke="#d98a5f" stroke-width="1.4" fill="none" opacity=".8"/>
    <g stroke="#5a4327" stroke-width="1.1">
      <path d="M64 58 l7 3 v6 l-7 -3 Z" fill="#996b3b"/>
      <ellipse cx="67.5" cy="59.5" rx="3.6" ry="1.6" fill="#c0714a"/>
      <path d="M64 58 q3.5 -4 7 3" fill="none" stroke-width="1.3"/>
    </g>
  </svg>`,
  iron_mine: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="80" rx="34" ry="8" fill="rgba(40,26,10,.25)"/>
    <polygon points="48,50 88,68 48,86 8,68" fill="#8cb84e" stroke="#5a4327" stroke-width="1.2"/>
    <polygon points="48,54 80,69 48,84 16,69" fill="#7ea840"/>
    <path d="M28 68 Q34 46 50 44 Q68 44 72 66 Q60 74 48 74 Q36 74 28 68 Z" fill="#968f7d" stroke="#5a4327" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M50 44 Q64 46 72 66 Q64 71 54 72 Q56 56 50 44 Z" fill="#7c766a"/>
    <path d="M36 54 l6 -3 M58 50 l5 4 M64 60 l5 -2" stroke="#5a4327" stroke-width="1.1" opacity=".6"/>
    <path d="M40 74 L40 62 Q48 56 56 62 L56 74 Z" fill="#2e2318" stroke="#5a4327" stroke-width="1.3"/>
    <path d="M40 62 Q48 56 56 62" fill="none" stroke="#996b3b" stroke-width="2.4"/>
    <path d="M40 74 L40 62 M56 62 L56 74" stroke="#996b3b" stroke-width="2.4"/>
    <path d="M62 70 L70 62" stroke="#5a4327" stroke-width="1.8"/>
    <path d="M70 62 q4 -3 8 0 q-4 -1 -8 0 Z" fill="#968f7d" stroke="#5a4327" stroke-width="1"/>
  </svg>`,
  crop_field: `<svg class="interior-building-svg sprite-v720" viewBox="0 0 96 96" xmlns="http://www.w3.org/2000/svg">
    <ellipse cx="48" cy="80" rx="34" ry="8" fill="rgba(40,26,10,.25)"/>
    <polygon points="48,50 88,68 48,86 8,68" fill="#8cb84e" stroke="#5a4327" stroke-width="1.2"/>
    <g stroke="#5a4327" stroke-width=".8">
      <polygon points="44,54 76,68 70,71 38,57" fill="#d9ae4b"/>
      <polygon points="36,58 68,72 62,75 30,61" fill="#c69a3e"/>
      <polygon points="28,62 60,76 54,79 22,65" fill="#d9ae4b"/>
    </g>
    <g stroke="#8a6d2a" stroke-width="1.4" fill="none" stroke-linecap="round">
      <path d="M40 56 v-6 M40 50 l-2.5 -2 M40 50 l2.5 -2"/>
      <path d="M56 63 v-6 M56 57 l-2.5 -2 M56 57 l2.5 -2"/>
      <path d="M34 66 v-6 M34 60 l-2.5 -2 M34 60 l2.5 -2"/>
    </g>
    <circle cx="40" cy="49" r="1.6" fill="#e8c25e" stroke="#8a6d2a" stroke-width=".7"/>
    <circle cx="56" cy="56" r="1.6" fill="#e8c25e" stroke="#8a6d2a" stroke-width=".7"/>
    <circle cx="34" cy="59" r="1.6" fill="#e8c25e" stroke="#8a6d2a" stroke-width=".7"/>
  </svg>`,
};

// v721 — Tiny Swords (Pixel Frog): the village gets one coherent pixel-art pack
// instead of the grey placeholder SVGs. Slice 1 = BUILDINGS (Blue set); slice 2
// (this) = the resource FIELDS. Buildings are single images. The Tree/Sheep field
// art ships as horizontal animation spritesheets, so we crop frame 0 with a CSS
// background rather than stretching the whole strip. Buildings with no pack match
// keep their v720 inline SVG: clay_pit (reddish clay) and iron_mine (grey ore) are
// already well-themed and the pack has no clay/iron art — inventing a rock/gold
// stand-in would read worse than what we have. Sizing lives in play.css (.ts-sprite
// / .ts-field) so the buildings can rise out of their tile without inline styles.
const TINY_SWORDS_SPRITES = {
  hq: "castle.png",         // village centre
  barracks: "barracks.png",
  warehouse: "house2.png",
  workshop: "monastery.png",
  market: "house1.png",
};
// Spritesheet fields: {png, frames} — a horizontal N-frame strip; we render frame 0.
const TINY_SWORDS_STRIPS = {
  lumberyard: { png: "tree1.png", frames: 6 },   // wood — chop-cycle strip, idle frame
  crop_field: { png: "sheep.png", frames: 12 },  // food — grazing strip, idle frame
};
function stylizedBuildingSpriteSvg(id){
  const key=String(id||"");
  const png=TINY_SWORDS_SPRITES[key];
  if(png){
    return `<img class="interior-building-svg ts-sprite" src="assets/tiny_swords/${png}" alt="" loading="lazy" draggable="false">`;
  }
  const strip=TINY_SWORDS_STRIPS[key];
  if(strip){
    // Frame 0 of a `frames`-wide horizontal strip: size the strip to frames× the box
    // width (so one frame exactly fills the box) and pin it to the left edge.
    return `<div class="interior-building-svg ts-sprite ts-field" role="img" aria-hidden="true" `+
      `style="background-image:url(assets/tiny_swords/${strip.png});background-size:${strip.frames*100}% 100%"></div>`;
  }
  return BUILDING_SPRITES_V1[key]||null;
}
window.stylizedBuildingSpriteSvg=stylizedBuildingSpriteSvg;
