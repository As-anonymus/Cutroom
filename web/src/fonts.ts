import '@fontsource/inter/400.css'; import '@fontsource/inter/600.css'; import '@fontsource/inter/700.css'; import '@fontsource/inter/900.css'
import '@fontsource/anton/400.css'; import '@fontsource/bebas-neue/400.css'; import '@fontsource/archivo-black/400.css'
import '@fontsource/montserrat/500.css'; import '@fontsource/montserrat/700.css'; import '@fontsource/montserrat/900.css'
import '@fontsource/poppins/500.css'; import '@fontsource/poppins/700.css'; import '@fontsource/poppins/900.css'
import '@fontsource/playfair-display/500.css'; import '@fontsource/playfair-display/700.css'; import '@fontsource/playfair-display/900.css'
import '@fontsource/space-grotesk/500.css'; import '@fontsource/space-grotesk/700.css'; import '@fontsource/caveat/500.css'; import '@fontsource/caveat/700.css'
import '@fontsource/noto-sans-devanagari/500.css'; import '@fontsource/noto-sans-devanagari/700.css'; import '@fontsource/noto-sans-devanagari/900.css'
import list from '@shared/fonts.json'
export const FONTS: Record<string, number[]> = Object.fromEntries(Object.entries(list).map(([k, v]) => [k, v.weights]))
/** Canvas does not trigger font loading, so load every face before the first preview frame. */
export const loadFonts = () => Promise.all(Object.entries(FONTS).flatMap(([f, ws]) => ws.map(w => document.fonts.load(`${w} 20px "${f}"`, f.startsWith('Noto') ? 'अ' : 'Ag'))))
