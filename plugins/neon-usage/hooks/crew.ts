// The crew: who can be asked for work, and the badge drawn on each one's button.

export type Agent = {
  id: 'owl' | 'vicki' | 'mouse' | 'rydia'
  name: string
  post: string
  /** Terminal stand-in for the badge. */
  glyph: string
  /** What this agent does, told to the model that drafts the task. */
  duty: string
  /** SVG shapes drawn inside a 40x40 badge. */
  art: string
}

const G = '#39ff14'
const W = '#f4fff2'
const K = '#050706'

export const CREW: readonly Agent[] = [
  {
    id: 'owl',
    name: 'Owl',
    post: 'Scout',
    glyph: '◎◎',
    duty: 'Research scout for game development and creative tooling (Unity, C#, rendering, audio, haptics, AI opponents, agent tooling). Gathers and summarizes findings; never writes code. One sweep is at most 8 searches and 5 cards.',
    // An owl whose eyes are twin radar scopes.
    art:
      `<path d="M8 6 L14 12 H26 L32 6 V26 L20 36 L8 26 Z" fill="none" stroke="${G}" stroke-width="1.6"/>` +
      `<circle cx="14.5" cy="19" r="4.5" fill="none" stroke="${G}" stroke-width="1.4"/><circle cx="25.5" cy="19" r="4.5" fill="none" stroke="${G}" stroke-width="1.4"/>` +
      `<circle cx="14.5" cy="19" r="1.6" fill="${W}"/><circle cx="25.5" cy="19" r="1.6" fill="${W}"/>` +
      `<path d="M17.5 25 L20 29 L22.5 25 Z" fill="${W}"/>`,
  },
  {
    id: 'vicki',
    name: 'Vicki',
    post: 'Archivist',
    glyph: '▤',
    duty: 'Librarian and canon-keeper. Triages the research inbox, writes briefs, records projects and preferences, adds sweep topics, and files Genesiels worldbuilding lore. No web research or code.',
    // An open data-tome with a star of lore above it.
    art:
      `<path d="M5 17 Q13 13 20 18 Q27 13 35 17 V33 Q27 29 20 34 Q13 29 5 33 Z" fill="none" stroke="${G}" stroke-width="1.6"/>` +
      `<path d="M20 18 V34 M9 21 L16 22 M9 25 L16 26 M24 22 L31 21 M24 26 L31 25" stroke="${G}" stroke-width="1.1" fill="none"/>` +
      `<path d="M20 3 L21.7 8.3 L27 10 L21.7 11.7 L20 17 L18.3 11.7 L13 10 L18.3 8.3 Z" fill="${W}"/>`,
  },
  {
    id: 'mouse',
    name: 'Mouse',
    post: 'Engineer',
    glyph: '⚙',
    duty: 'Senior engineer. Writes, refactors, debugs and reviews code, especially Unity/C# game code.',
    // A mouse with circuit-board ears and whiskers.
    art:
      `<circle cx="10" cy="11" r="6.5" fill="none" stroke="${G}" stroke-width="1.6"/><circle cx="30" cy="11" r="6.5" fill="none" stroke="${G}" stroke-width="1.6"/>` +
      `<circle cx="10" cy="11" r="2" fill="${G}"/><circle cx="30" cy="11" r="2" fill="${G}"/>` +
      `<path d="M12 18 L20 14 L28 18 L24 29 L20 35 L16 29 Z" fill="${K}" stroke="${G}" stroke-width="1.6"/>` +
      `<circle cx="17" cy="23" r="1.6" fill="${W}"/><circle cx="23" cy="23" r="1.6" fill="${W}"/>` +
      `<path d="M15 29 L5 27 M15 31 L6 34 M25 29 L35 27 M25 31 L34 34" stroke="${W}" stroke-width="0.9" fill="none"/>`,
  },
  {
    id: 'rydia',
    name: 'Rydia',
    post: 'Fabricator',
    glyph: '◇',
    duty: '3D prop builder. Builds game props procedurally in Blender as Python and packs them for Unity with LODs, collision, textures and preview renders.',
    // A wireframe prop materialising in the fabricator.
    art:
      `<path d="M20 4 L33 11 V26 L20 33 L7 26 V11 Z M7 11 L20 18 L33 11 M20 18 V33" fill="none" stroke="${G}" stroke-width="1.6" stroke-linejoin="round"/>` +
      `<circle cx="20" cy="4" r="2" fill="${W}"/><circle cx="7" cy="11" r="2" fill="${W}"/><circle cx="33" cy="11" r="2" fill="${W}"/><circle cx="20" cy="18" r="2" fill="${W}"/>` +
      `<path d="M8 37 H32" stroke="${G}" stroke-width="1.6" stroke-dasharray="3 2"/>`,
  },
]

/** The badge as a complete SVG document: a chamfered hatch with the art inside. */
export const badge = (agent: Agent): string =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44" viewBox="-4 -4 48 48">` +
  `<path d="M2 -3 H38 L43 2 V38 L38 43 H2 L-3 38 V2 Z" fill="${K}" stroke="${G}" stroke-width="1"/>` +
  agent.art +
  `</svg>`
