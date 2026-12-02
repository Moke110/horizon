import {readdir,readFile} from 'node:fs/promises';
import {join,relative} from 'node:path';

const root = new URL('./src/', import.meta.url);
const named = 'aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato transparent turquoise violet wheat white whitesmoke yellow yellowgreen'.split(' ').join('|');
const literal = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{4}|[0-9a-f]{3})(?![\w-])|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\s*\(/i;
const namedValue = new RegExp('(?<![\\w-])(?:'+named+')(?![\\w-])','i');
const quotedColor = new RegExp('(["\x27])(?:'+named+')\\1','i');
const colorProperty = /(?:^|[;{\s])(?:color|background(?:-color)?|border(?:-[\w-]+)?|outline(?:-color)?|box-shadow|text-shadow|fill|stroke|accent-color|caret-color|stop-color|flood-color|backgroundColor|borderColor|symbolColor)\s*[:=]\s*([^;}\n<>]+)/gi;
const entries = await readdir(root,{recursive:true,withFileTypes:true});
const errors = [];
for(const file of entries){
  if(!file.isFile() || !/\.(?:css|tsx?|jsx?|html|svg)$/i.test(file.name))continue;
  const path=join(file.parentPath,file.name);
  const lines=(await readFile(path,'utf8')).split(/\r?\n/);
  for(const [index,line] of lines.entries()){
    const invalid=literal.exec(line) || quotedColor.exec(line) || [...line.matchAll(colorProperty)].find(match=>namedValue.test(match[1]));
    if(invalid)errors.push(relative(process.cwd(),path)+':'+(index+1)+' '+invalid[0].slice(0,64));
  }
}
if(errors.length)throw Error('Use the desktop palette for control colors.\n'+errors.join('\n'));
