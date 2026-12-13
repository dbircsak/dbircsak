# Conquer the Base

[DBircsak's Place](../) · [All pages](../#all-pages)

[Conquer the Base](../files/ctb/ctb24beta6.zip) requires no addons. Your OFP must be version 1.91 or higher.  

<strong>October 12, 2005</strong> 

[dlCTI is done](../dlcti/)!! Please go check it out!  

<strong>October 7, 2005</strong> 

We're going to rename CTB to dlCTI.  
I forgot to mention this [readme.txt](../files/ctb/readme.txt) was in Beta 6.  

<strong>September 8, 2005</strong> 

[Beta 6](../files/ctb/ctb24beta6.zip) is ready.  
New: Upgrades - commander has ability to upgrade buildings, adding more buy options  
New: Bank - can now transfer funds to other players  
New: Comm Center - can request air drops at specified map marker for troops, ammo, armor, etc.  
New: Leave AI in base and you can ask them from the field to buy something, bringing up the buy dialog on your screen  
New: Quick vehicle enter/exit - by pressing E when you are pushing against a vehicle you will instantly warp into it, like the Battlefield series  
Fix: AI will build a more well laid out base rather than just random spots  

<strong>August 7, 2005</strong> 

Beta 5 version for Tonal Island (unavailable in archive).  
Fixed: Shrunk respawn circles, added MHQ map marker, added time of day option, STOPPED SERVER FROM BUILDING WHOLE BASE if human player was controlling! Now the base buildings build when and where YOU place them. Not all clumped together.  
Also modified the scripts so even easier to change complete CTB over to another addon (like BAS). You should only need to modify one file, [lists.sqs](../files/ctb/lists.txt)!  
Also made both sides have helicopters, players start with RPG, and there are some starting vehicles along with the MPF. Thanks to FragHaus for helping me to test this!  

<strong>December 17, 2003</strong> 

I've chopped up the scripts in CTB and split it so you can see how to do some of the scripting in your own missions.  

[ctbmarkers.zip](../files/ctb/ctbmarkers.zip) A simple mission with a script that shows marks on each teammate's location while you play  
[ctbarmory.zip](../files/ctb/ctbarmory.zip) A map with an Armory for each side in it to make stuff from  
[ctbhangar.zip](../files/ctb/ctbhangar.zip) A map with a Hangar for each side in it to make stuff from  
[ctbequip.zip](../files/ctb/ctbequip.zip) Whenever someone (even AI) respawn, this map shows how to equip them with weapons  
[ctbcandh.zip](../files/ctb/ctbcandh.zip) Simple capture and hold mission  
[ctbai.zip](../files/ctb/ctbai.zip) Computer controlled players get flags in capture and hold mission (adds to ctbcandh.zip)  

<strong>December 4, 2003</strong> 

Thanks to some good feedback from macguba, I've made some slight changes to the briefing. So the Beta 4 below is now different than the one released a few days ago, and hopefully it's a bit more clear as to how the mission works.  

<strong>December 1, 2003</strong> 

It took more than a month but the end result is great. But don't listen to me, decide for yourself! Conquer the Base (Beta 4) (unavailable in archive)  

Take the Mobile Production Facility and build a base (armory, garage, barracks, repair depot, hospice, hangar, shipyard, and ammo depot) then buy equipment from these buildings  
Up to 24 players  
No vehicle limit  
AI support (they can build a base, buy equipment, capture flags, and even get in and out of transports)  
Briefing with pictures of the buildings  
Scripts written to be efficient and short (easy to modify), the entire code is only twenty script files ([lists.sqs](../files/ctb/lists.txt) has the arrays of stuff buildings can make)  
Almost no overhead to reduce lag, not many variables are passed between client and server (in fact all building and purchasing is done client side) (the only information passed is when a flag is captured, a team gets money, or a vehicle is made)  
You can only purchase AI driven vehicles if the building is near a barracks  
New vehicles added: Boat with HE, M2 with HE, OH-58 with TOW, and Su25 with LGB  
Repair truck can build a campsite where mercenaries can be hired  
Your 11 AI teammates as well as the other officers are marked on the map  
From the map, click on a building your team owns and your respawn will be set there  
You can taxi planes (turn them) to find a good takeoff spot  

Please send comments, bug reports, and suggestions  

<strong>November 13, 2003</strong> 

I've totally rewritten Conquer the Base. It is now very different. And yet it is now much more like CTI. I removed the starting base. Instead you start with the MPF which allows you to make various buildings. You can build two of every building, and the commander's responsibility is to just build the base. The buildings don't cost anything, and he (or she) doesn't get any more money than anyone else.  

I've also shrunk the code down a lot more. It is very clean and not much to read so it should be easy to modify.  

I will release soon. I still need to add some stuff. 

![bas](../files/ctb/bas.jpg) 

![map](../files/ctb/map.jpg) 

Talk about CTB at the [BI forums](http://www.flashpoint1985.com/cgi-bin/ikonboard311/ikonboard.cgi?s=2171ed44b3d2f1d2020666c661a14484;act=ST;f=55;t=34061) or [OFPEC](http://www.ofpec.com/yabbse/index.php?board=23;action=display;threadid=13246) or [MFCTI](https://sourceforge.net/forum/forum.php?thread_id=931013&forum_id=241625) 

To see how easy it is to modify CTB, check out [lists.sqs](../files/ctb/lists.txt). This one file defines which buildings can build what. There are three types of buildings: those that "buy" vehicles, those that "hire" men, and those that "equip" players with weapons. 

<strong>September 23, 2003</strong> 

![ctb](../files/ctb/ctb.jpg) 

![garage](../files/ctb/garage.jpg) 

Comments? Send to Doolittle - dbircsak at gmail.com 

[Image](http://www.ofpnews.info/ofp/modules/news/) 

[Image](http://www.ofpec.com/) 

[MF Conquer the Island](http://mfcti.sourceforge.net/index.html) 

![ctbclick](../files/ctb/ctbclick.gif)
