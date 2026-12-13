# True Artillery and Vehicle Respawn

[DBircsak's Place](../) · [All pages](../#all-pages)

True Artillery

Vehicle Respawn

Vehicle Abandoned Respawn

by Doolittle

dbircsak@earthlink.net

for Operation Flashpoint 1.85

If you use any of these scripts, give me credit!  They are copyright 2002 Darrell "Doolittle" Bircsak.  None of this code may be used in any product that is sold for money (or bartered) without the author's permission.  Long live Flashpoint!

For the artillery to work, we will use onMapSingleClick to see where the user wants the shell fired.  The "howitzer.sqs" script will then be called on a map click.  On the example map I have placed howitzerW_1, howitzerW_2, howitzerW_3, howitzerE_1, howitzerE_2, and howitzerE_3.  They are objects, I am using an M60 and T80 respectively.  They could very well just be H (Hidden).  The point is we need a reference point for our gun location.  Hopefully you will see how I linked together several guns in "howitzer.sqs".  Note I am also doing some new 1.85 stuff with preprocessFile where basically I am saving a function to memory (CannonFunction).  I did this so that I could get return values from the guns since I wanted to use more than one.  I didn't want to get back three messages that something was out of range.

An artillery barrage can be fired from each side every 15 seconds (_cannontime).

<strong>*** *** *** init.sqs *** *** ***</strong>

onMapSingleClick "[player, _pos, _units, _shift, _alt] exec ""howitzer.sqs"""

CannonFunction = preprocessFile "cannon.sqf"

howitzerWtime = 0

howitzerEtime = 0

<strong>*** *** *** howitzer.sqs *** *** ***</strong>

_cannontime = 15

_side = side (_this select 0)

_pos = _this select 1

_units = _this select 2

_shift = _this select 3

_alt = _this select 4

? _side == east : goto "cannonE"

goto "cannonW"

#busy

[_side, "hq"] sidechat "BUSY WITH OTHER MISSION."

exit

#range

[_side, "hq"] sidechat "EXCESSIVE RANGE TO TARGET."

exit

#complete

[_side, "hq"] sidechat "FIRE REQUEST COMPLETE."

exit

#cannonW

? howitzerWtime &gt; time : goto "busy"

_return = [howitzerW_1, _pos, _units, _shift, _alt] call CannonFunction

;If one is out of range, they probably all are

? _return == "RANGE" : goto "range"

_return = [howitzerW_2, _pos, _units, _shift, _alt] call CannonFunction

_return = [howitzerW_3, _pos, _units, _shift, _alt] call CannonFunction

howitzerWtime = time + _cannontime

publicVariable "howitzerWtime"

goto "complete"

#cannonE

? howitzerEtime &gt; time : goto "busy"

_return = [howitzerE_1, _pos, _units, _shift, _alt] call CannonFunction

;If one is out of range, they probably all are

? _return == "RANGE" : goto "range"

_return = [howitzerE_2, _pos, _units, _shift, _alt] call CannonFunction

_return = [howitzerE_3, _pos, _units, _shift, _alt] call CannonFunction

howitzerEtime = time + _cannontime

publicVariable "howitzerEtime"

goto "complete"

<strong>*** *** *** cannon.sqf *** *** ***</strong>

private ["_muzzle", "_src", "_tgt", "_units", "_shift", "_alt", "_return"];

private ["_x", "_y", "_dist", "_dir", "_tmp", "_angle", "_hyp", "_vx", "_vz", "_vy", "_type", "_obj"];

_muzzle = 180;

_src = getPos (_this select 0);

_tgt = _this select 1;

_units = _this select 2;

_shift = _this select 3;

_alt = _this select 4;

_x = ((_tgt select 0) - (_src select 0));

_z = ((_tgt select 1) - (_src select 1));

_dist = sqrt ((_x * _x) + (_z * _z));

_dir = _z atan2 _x;

_tmp = ((9.8 * _dist) / (_muzzle * _muzzle));

if (_tmp &gt; -1 &amp;&amp; _tmp &lt; 1) then {

_angle = (asin _tmp) / 2;

_dir = _dir - 1 + random 2;

_angle = _angle - 1 + random 2;

_vy = _muzzle * sin _angle;

_hyp = _muzzle * cos _angle;

_vx = _hyp * cos _dir;

_vz = _hyp * sin _dir;

_type = "Shell105";

if (_shift) then {_type = "Heat105"};

if (_alt) then {_type = "SmokeShell"};

_obj = _type camCreate [_src select 0, _src select 1, 3];

_obj setVelocity [_vx, _vz, _vy];

_obj setDir -(_dir - 90);

"Cannon30HE" camCreate [_src select 0, _src select 1, 0];

_return = "COMPLETE";

} else {

_return = "RANGE";

};

_return

Mission makers need only include the top lines from init.sqs, all of vehicle.sqs, killed.sqs, and getout.sqs.  All vehicles that you want to respawn, put [this] exec "vehicle.sqs" in their Initialization field!!  See the included mission for example.

For vehicle respawn we are also going to use a new 1.85 function, addEventHandler.  I'm also going to use a trick here.  I am going to "remember" where each vehicle starts on the map by saving that location inside the handler string that gets sent when the "Killed" event happens.  The "getout.sqs" is the script that handles if a vehicle has been left somewhere like off on some far away mountain.  A nice thing OFP does is drop any dead bodies out of the vehicle.  Like if someone was driving a jeep and the driver was killed but the jeep still worked, usually that jeep would then sit there for the rest of the game.  Well this "getout.sqs" script will see that no one is inside and using it anymore, so it will destroy the vehicle.  This is when the "killed.sqs" script will take over and respawn it back at base!  I wish every map maker would put this in!

Vehicle's will respawn in 180 seconds, they will destruct in 120 seconds if empty for that amount of time.

<strong>*** *** *** vehicle.sqs *** *** ***</strong>

_obj = _this select 0

;Respawn vehicle part

_pos = getPos _obj

_dir = getDir _obj

_handler = format ["[_this, %1, %2] exec ""killed.sqs""", _pos, _dir]

_obj addEventHandler ["Killed", _handler]

;Destroy abandoned vehicle part

_obj addEventHandler ["GetOut", "_this exec ""getout.sqs"""]

<strong>*** *** *** killed.sqs *** *** ***</strong>

_obj = (_this select 0) select 0

~180

;Killed is also called with setDammage (this script runs twice &amp; the second time nothing happens)

? alive _obj : exit

_pos = _this select 1

_dir = _this select 2

_obj setPos _pos

_obj setDir _dir

_obj setVelocity [0, 0, 0]

;We do this weird thing below so that the vehicle will not crumple again!

_obj setDammage 0.3

~0.5

_obj setDammage 0.1

~0.5

_obj setDammage 0

_obj setFuel 1

;Rearm!

_weapons = weapons _obj

removeAllWeapons _obj

"_obj addMagazine _x" forEach _weapons

<strong>*** *** *** getout.sqs *** *** ***</strong>

_obj = _this select 0

? !alive _obj : exit

? count crew _obj &gt; 0 : exit

~120

;Has anyone gotten in since we started that timer?

? !alive _obj : exit

? count crew _obj &gt; 0 : exit

;Did the vehicle die and is it now just sitting at a respawn spot?

? fuel _obj == 1 : exit

;Do this so that there is no massive explosion!

_obj setFuel 0

removeAllWeapons _obj

_obj setDammage 1
