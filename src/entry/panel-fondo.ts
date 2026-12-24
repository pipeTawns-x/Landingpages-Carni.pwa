// The background of every page of the panel: the store's own scene, with its stylesheet and its
// five stills as they are (never copied), moved by src/panel/fondo/escena.ts. The glass over it is
// backend/static/panel/vidrio.css.
import '../../css/components/boutique-scene.css';
import { animarEscena } from '../panel/fondo/escena';

const tomas = import.meta.glob<string>('../boutique/*.webp', { eager: true, query: '?url', import: 'default' });
const escena = document.querySelector<HTMLElement>('.boutique-scene');

if (escena) animarEscena(escena, (toma, ancho) => tomas[`../boutique/${toma + 1}-${ancho}.webp`]);
