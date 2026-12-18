// Sport registry for the front end. A sport module only describes what is
// specific to that sport; the views draw everything else from the JSON the
// pipeline writes. To add a sport, add a module here and a matching
// pipeline/sports/<id> package.
import nfl, { GLOSSARY as NFL_GLOSSARY } from './nfl.js';
import nba, { GLOSSARY as NBA_GLOSSARY } from './nba.js';
import cfb, { GLOSSARY as CFB_GLOSSARY } from './cfb.js';

export const SPORTS = { nfl, cfb, nba };
// Shown greyed out in the header until their pipeline exists.
export const COMING = ['MLB', 'NHL'];

export const GLOSSARY = { nfl: NFL_GLOSSARY, cfb: CFB_GLOSSARY, nba: NBA_GLOSSARY };
