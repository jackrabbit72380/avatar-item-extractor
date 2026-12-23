"""The shoulder and elbow turns the posed previews and the gate share.

The shoulder swings the arm out to the side about the model's forward axis,
about its own head, the left side one way and the right side the other. The
elbow bends the forearm forward about the hinge the upper arm carries: at rest
that hinge is the lateral axis squared to the upper arm, and it turns with the
shoulder, so after the shoulder lift it stands nearly vertical and the forearm
curls forward from the elbow like an arm.

Why this is a module. The posed previews (tools/render_pose.py,
tools/render_figure.py) and the checks that measure their picture
(tools/test_arm_seam.py, tools/test_shoulder_socket.py,
tools/test_shoulder_gap.py, tools/test_shoulder_clearance.py) must make the
same turns, or a check measures a pose no picture shows. They all call this.

What was wrong before v383. The elbow used to be turned 60 degrees about the
model's lateral axis after the shoulder had already lifted the arm out to the
side. The lateral axis then runs almost along the forearm, so the turn twisted
the sleeve 60 degrees about the bone at the elbow ring: the posed quarter at
80/60 read as a wrenched, broken arm, while the skeleton itself barely bent
(8 degrees at rest, 9 after). Turning about the hinge the upper arm carries
bends the bone the full 60 degrees and the sleeve stays round.

Everything here runs inside Blender on the built armature.
"""
import math

import bpy
from mathutils import Matrix, Vector


def elbow_hinge(armature, side, sign, shoulder):
    """The elbow's hinge axis in model space after the shoulder turn."""
    upper = armature.data.bones["bip01 %s upperarm" % side].head_local
    fore = armature.data.bones["bip01 %s forearm" % side].head_local
    along = (fore - upper).normalized()
    lateral = Vector((0.0, 1.0, 0.0))
    hinge = lateral - along * lateral.dot(along)
    hinge.normalize()
    return Matrix.Rotation(math.radians(shoulder * sign), 3, "X") @ hinge


def turn_arms(armature, shoulder, elbow):
    """Swing both arms out to the side, then bend both elbows forward."""
    for side, sign in (("l", 1.0), ("r", -1.0)):
        upper = armature.pose.bones.get("bip01 %s upperarm" % side)
        fore = armature.pose.bones.get("bip01 %s forearm" % side)
        if upper is None or fore is None:
            raise SystemExit("no upperarm or forearm bone for the %s side" % side)
        if shoulder:
            head = upper.matrix.translation.copy()
            spin = Matrix.Rotation(math.radians(shoulder * sign), 4, "X")
            upper.matrix = (Matrix.Translation(head) @ spin
                            @ Matrix.Translation(-head)) @ upper.matrix
            bpy.context.view_layer.update()
        if elbow:
            hinge = elbow_hinge(armature, side, sign, shoulder)
            head = fore.matrix.translation.copy()
            spin = Matrix.Rotation(math.radians(-elbow), 4, hinge)
            fore.matrix = (Matrix.Translation(head) @ spin
                           @ Matrix.Translation(-head)) @ fore.matrix
            bpy.context.view_layer.update()
    bpy.context.view_layer.update()
