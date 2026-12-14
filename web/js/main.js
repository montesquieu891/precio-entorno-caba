/* Lüga: interfaz web. Habla con la API de precio_entorno.api. Entrada de los módulos de web/js. */

// estado.js va primero: su estado inicial usa constantes de datos, formato y geometría, que importan el estado
// a su vez. Entrando por acá, esos módulos terminan de cargarse antes de que se arme el estado.
import './estado.js';
import { iniciar } from './inicio.js';

iniciar();
