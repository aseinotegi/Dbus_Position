/* Estado compartido de la interfaz y constantes de refresco. `crearEstado` recibe lo que toca del navegador (la
   dirección, Leaflet, el almacén local) para poder probarse desde Node sin DOM. */
export const REFRESCO_MS = 15000;   // el GPS de Dbus llega cada ~2 min: no hace falta preguntar más a menudo
export const REFRESCO_CERCA_MS = 20000;

export function crearEstado(params, L, almacen) {
  return {
    rutas: [],
    seleccion: new Set((params.get('lineas') || '').split(',').filter(Boolean)), // vacía = todas con GPS
    favoritas: null,
    datos: null, recibido: 0, errorServidor: null,
    marcadores: new Map(), capasLinea: {}, paradasLinea: {},
    todas: [],                                   // paradas de todos los operadores (planificador)
    tab: 'buses',
    fantasmas: new Map(),                        // id -> {marker, linea}: posición estimada
    verEstimacion: almacen.getItem('mapa-buses.estimacion') !== 'no',   // por defecto, estimada: el GPS llega con ~2 min
    yo: null, yoMarker: null, capaCerca: L.layerGroup(), cerca: null, cercaTimer: null,
    // A9-1 (#176): el lugar elegido para Cerca NO es la ubicación de la persona (no va en `yo`); `ubicacion`: pendiente | ok | denegada | fallo | no-disponible
    puntoCerca: null, ubicacion: 'pendiente', cercaTitulo: null,
  };
}
