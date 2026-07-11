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
};

function stylizedBuildingSpriteSvg(id){
  return BUILDING_SPRITES_V1[String(id||"")]||null;
}
window.stylizedBuildingSpriteSvg=stylizedBuildingSpriteSvg;
