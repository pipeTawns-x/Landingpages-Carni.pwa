/** The photo of the profile: cut to a square and made small here, before it leaves the device. */

import { api } from '@src/lib/api';

export const LADO = 256;
export const TIPOS = 'image/jpeg,image/png,image/webp';
export const NO_SE_ABRE = 'No pudimos abrir esa imagen. Prueba con una foto en JPG, PNG o WebP.';

/**
 * The square of a `ancho` × `alto` picture that is kept. In a tall photo the face is above the
 * middle, so the cut leaves out more from below than from above.
 */
export function cuadroDe(ancho: number, alto: number): { x: number; y: number; lado: number } {
  const lado = Math.min(ancho, alto);
  return { x: Math.round((ancho - lado) / 2), y: Math.round((alto - lado) * 0.35), lado };
}

/** A new 256 px JPEG with only the picture: the place and the camera of the original stay behind. */
export async function recortar(archivo: Blob): Promise<Blob> {
  let original: ImageBitmap;
  try {
    original = await createImageBitmap(archivo);
  } catch {
    throw new Error(NO_SE_ABRE);
  }
  const lienzo = document.createElement('canvas');
  lienzo.width = LADO;
  lienzo.height = LADO;
  const pincel = lienzo.getContext('2d');
  if (!pincel) throw new Error(NO_SE_ABRE);
  const { x, y, lado } = cuadroDe(original.width, original.height);
  // A JPEG has no transparency: what was clear gets the cream of the window instead of black.
  pincel.fillStyle = '#fff4e4';
  pincel.fillRect(0, 0, LADO, LADO);
  pincel.imageSmoothingQuality = 'high';
  pincel.drawImage(original, x, y, lado, lado, 0, 0, LADO, LADO);
  original.close();
  const foto = await new Promise<Blob | null>((listo) => lienzo.toBlob(listo, 'image/jpeg', 0.86));
  if (!foto) throw new Error(NO_SE_ABRE);
  return foto;
}

export const subirFoto = async (archivo: Blob): Promise<void> => {
  const foto = await recortar(archivo);
  await api.put('cuenta/foto/', foto, { headers: { 'Content-Type': foto.type } });
};

export const quitarFoto = (): Promise<unknown> => api.delete('cuenta/foto/');
