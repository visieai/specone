// The app's clock. Code calls now(); tests call setClock(() => new Date(...)).
let clock = () => new Date();

export const now = () => clock();
export function setClock(fn) {
  clock = fn;
}
