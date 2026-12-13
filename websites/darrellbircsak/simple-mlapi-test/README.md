# Simple MLAPI Test

2020-09-14  
[All posts](../)

I wanted to try out [MLAPI](https://mlapi.network) for Unity. Here's a picture of the Scene I made running a Host (left) and Client (right).

![mlapi test](images/mlapi_test.jpg)

I've posted the code to [GitHub](https://github.com/dbircsak/blog/tree/master/SimpleMLAPITest). Here's how I made the Scene:

<pre>Download MLAPI
Assets &gt; Import Package &gt; Custom Package... &gt; MLAPI-Installer.unitypackage &gt; Import
Window &gt; MLAPI &gt; Install

GameObject &gt; Create Empty &gt; Rename NetworkingManager
Add Component &gt; MLAPI &gt; NetworkingManager &gt; Select transport... &gt; UnetTransport
Add Component &gt; New script &gt; NetworkGUI.cs

GameObject &gt; 3D Object &gt; Capsule &gt; Rename Player
Add Component &gt; Character Controller
Add Component &gt; MLAPI &gt; NetworkedObject
Add Component &gt; MLAPI &gt; NetworkedTransform
Add Component &gt; New script &gt; ThirdPersonController.cs
(Also add a Cube as a Visor to Capsule and set Box Collider off so it doesn't interfere with our camera)
Create &gt; Material &gt; Black &gt; Add to Visor for cool factor

Create prefab of Player, drop in NetworkedPrefabs of NetworkingManager and set Default Player Prefab

GameObject &gt; Create Empty &gt; Rename PlayerStart</pre>

Note I couldn't figure out how to tell how much data was being sent out on the network with MLAPI so I used their NetworkProfiler to [estimate bytes per second](https://github.com/dbircsak/blog/blob/master/SimpleMLAPITest/Assets/NetworkGUI.cs) sent/received.
