using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using Imas.Data.Serialized.Sway;
using JetBrains.Annotations;
using OpenMLTD.MillionDance.Entities.Pmx;
using OpenMLTD.MillionDance.Entities.Pmx.Extensions;
using OpenMLTD.MillionDance.Extensions;
using OpenMLTD.MillionDance.Utilities;
using OpenTK;

namespace OpenMLTD.MillionDance.Core {
    partial class PmxCreator {

        private sealed partial class Physics {

            private readonly PmxCreator _pmxCreator;
            private readonly float _scale;

            // In a PMX collision mask a set bit enables contact with that group.
            // Anchors carry motion only and never participate in contacts.
            private const int Torso = 1, Arms = 2, Legs = 3;
            private const int Hair = 5, Skirt = 6, Chest = 7, Accessory = 8, Anchor = 9;

            internal Physics([NotNull] PmxCreator pmxCreator) {
                _pmxCreator = pmxCreator;
                _scale = pmxCreator._conversionConfig.ScaleToPmxSize ? pmxCreator._scalingConfig.ScaleUnityToPmx : 1f;
            }

            [NotNull]
            internal PhysicsObject ImportPhysics([NotNull] PmxBone[] bones, [NotNull] PmxVertex[] vertices,
                [NotNull] SwayController bodySway, [NotNull] SwayController headSway) {
                var bodies = new List<PmxRigidBody>();
                var joints = new List<PmxJoint>();
                var swayByBone = new Dictionary<int, SwayBone>();

                // A SwayBone describes the rotating segment starting at this bone. Its
                // endpoint inherits the rotation unless it has a sway entry of its own.
                foreach (var sway in bodySway.SwayBones.Concat(headSway.SwayBones)) {
                    var bone = ResolveBone(bones, sway.Path);
                    if (bone == null || bone.ParentIndex < 0 || sway.Type != ColliderType.Sphere) {
                        Trace.WriteLine($"Skipping unsupported or missing sway bone {sway.Path}");
                        continue;
                    }

                    swayByBone[bone.BoneIndex] = sway;
                }

                // On a long dress, Unity's end bone can be halfway down the
                // cloth. Measure the hem from the final weighted mesh instead.
                var lowest = bones.Select(b => b.InitialPosition.Y).ToArray();
                foreach (var vertex in vertices) {
                    foreach (var weight in vertex.BoneWeights) {
                        if (weight.IsValid && weight.Weight > 0.2f) {
                            lowest[weight.BoneIndex] = Math.Min(lowest[weight.BoneIndex], vertex.Position.Y);
                        }
                    }
                }
                var colliders = AddColliders(bones, bodySway.Colliders.Concat(headSway.Colliders), bodies);
                var thighs = colliders.Where(c => c.GroupIndex == Legs).OrderByDescending(c => c.Position.Y).Take(2)
                    .OrderBy(c => c.Position.X).ToArray();
                var bodyIndex = new Dictionary<int, int>();
                var depth = new Dictionary<int, int>();

                // Use the actual PMX hierarchy. The body and the head may both have
                // ATAMA nodes, and only one of them follows the animated head.
                foreach (var bone in bones) {
                    if (!swayByBone.TryGetValue(bone.BoneIndex, out var sway)) {
                        continue;
                    }

                    var parent = bones[bone.ParentIndex];
                    if (!bodyIndex.TryGetValue(parent.BoneIndex, out var parentIndex)) {
                        parentIndex = bodies.Count;
                        bodyIndex.Add(parent.BoneIndex, parentIndex);
                        bodies.Add(new PmxRigidBody {
                            Name = parent.Name + "_anchor",
                            NameEnglish = parent.NameEnglish + "_anchor",
                            BoneIndex = parent.BoneIndex,
                            KineticMode = KineticMode.Static,
                            GroupIndex = Anchor,
                            BoundingBoxKind = BoundingBoxKind.Sphere,
                            BoundingBoxSize = new Vector3(0.008f * _scale, 0, 0),
                            Position = bone.InitialPosition
                        });
                    }

                    // MillionDance emits the avatar skeleton in parent-first order.
                    var level = depth.TryGetValue(parent.BoneIndex, out var parentLevel) ? parentLevel + 1 : 0;
                    depth.Add(bone.BoneIndex, level);
                    var child = Array.Find(bones, b => b.ParentIndex == bone.BoneIndex && swayByBone.ContainsKey(b.BoneIndex))
                        ?? Array.Find(bones, b => b.ParentIndex == bone.BoneIndex);
                    var delta = child != null
                        ? child.InitialPosition - bone.InitialPosition
                        : bone.InitialPosition - parent.InitialPosition;
                    // A grouping transform can be far from a terminal bone.
                    if (child == null && delta.Length > 0.10f * _scale) {
                        delta = delta.Normalized() * (0.10f * _scale);
                    }

                    var single = level == 0 && (child == null || !swayByBone.ContainsKey(child.BoneIndex));
                    var body = CreateBody(bone, sway, delta, level);
                    Vector3? panel = null;
                    if (body.GroupIndex == Skirt) {
                        var span = bone.InitialPosition.Y - lowest[bone.BoneIndex];
                        if (single && thighs.Length == 2 && span > 0.12f * _scale) {
                            panel = FitSkirt(body, bone, span, thighs);
                        }
                        EnableContact(body, Legs, colliders);
                    } else if (body.GroupIndex == Hair) {
                        // A single long segment needs contact near the tip.
                        // Multi-link hair already has a separate tip body.
                        if (single && delta.Y < -0.115f * _scale) {
                            body.Position = bone.InitialPosition + 0.71f * delta;
                        }
                        EnableContact(body, Torso, colliders);
                        EnableContact(body, Arms, colliders);
                    }
                    bodyIndex.Add(bone.BoneIndex, bodies.Count);
                    joints.Add(CreateJoint(bone, body, sway, level, parentIndex, bodies.Count, panel));
                    bodies.Add(body);
                }

                return new PhysicsObject(bodies.ToArray(), joints.ToArray());
            }

            private PmxBone ResolveBone(PmxBone[] bones, string path) {
                var name = _pmxCreator._boneLookup.GetPmxBoneName(path.Replace(BoneLookup.BoneNamePart_BodyScale, string.Empty));
                return Array.Find(bones, bone => bone.Name == name);
            }

            // Use the final bind-pose endpoints, including the arm rotation in Generic
            // MMD mode. Only model contacts which help keep the cloth off the body.
            private List<PmxRigidBody> AddColliders(PmxBone[] bones, IEnumerable<SwayCollider> source, List<PmxRigidBody> bodies) {
                var colliders = new List<PmxRigidBody>();
                foreach (var group in source.Where(c => c.Type == ColliderType.Capsule && c.Radius > 0).GroupBy(c => c.Path)) {
                    // Some outfits include concentric capsules for different Unity hit tests.
                    var collider = group.OrderByDescending(c => c.Radius).First();
                    int targetGroup;
                    string childName;
                    switch (collider.Path.BreakLast('/')) {
                        case "MOMO_L": targetGroup = Legs; childName = "HIZA_L"; break;
                        case "MOMO_R": targetGroup = Legs; childName = "HIZA_R"; break;
                        case "HIZA_L": targetGroup = Legs; childName = "ASHI_L"; break;
                        case "HIZA_R": targetGroup = Legs; childName = "ASHI_R"; break;
                        case "MUNE1": targetGroup = Torso; childName = "MUNE2"; break;
                        case "MUNE2": targetGroup = Torso; childName = "KUBI"; break;
                        case "KATA_L": targetGroup = Arms; childName = "UDE_L"; break;
                        case "KATA_R": targetGroup = Arms; childName = "UDE_R"; break;
                        case "UDE_L": targetGroup = Arms; childName = "TE_L"; break;
                        case "UDE_R": targetGroup = Arms; childName = "TE_R"; break;
                        default: continue;
                    }

                    var bone = ResolveBone(bones, collider.Path);
                    var end = ResolveBone(bones, collider.Path + "/" + childName);
                    if (bone == null || end == null || end.ParentIndex != bone.BoneIndex) {
                        continue;
                    }

                    var axis = end.InitialPosition - bone.InitialPosition;
                    var length = axis.Length;
                    if (length < 0.001f * _scale) {
                        continue;
                    }

                    // Capsules are symmetric around their local Y axis.
                    if (axis.Y < 0) {
                        axis = -axis;
                    }
                    var roll = (float)Math.Atan2(-axis.X, axis.Y);
                    var pitch = (float)Math.Asin(MathHelper.Clamp(axis.Z / length, -1f, 1f));
                    // Cover the sleeve as well as the arm, then trim to clear the
                    // actual hair in the bind pose when enabling arm contacts.
                    var radius = (targetGroup == Arms ? 1.54f : targetGroup == Torso ? 0.91f : 1f) * collider.Radius * _scale;
                    var body = new PmxRigidBody {
                        Name = bone.Name, NameEnglish = bone.NameEnglish,
                        BoneIndex = bone.BoneIndex,
                        GroupIndex = targetGroup,
                        KineticMode = KineticMode.Static,
                        Position = (bone.InitialPosition + end.InitialPosition) * 0.5f,
                        RotationAngles = new Vector3(pitch, 0, roll),
                        BoundingBoxKind = BoundingBoxKind.Capsule,
                        BoundingBoxSize = new Vector3(radius, length * (targetGroup == Legs ? 0.972f : 0.9f), 0)
                    };
                    body.PassGroup.Block(targetGroup == Legs ? Skirt : Hair);
                    colliders.Add(body);
                    bodies.Add(body);
                }
                return colliders;
            }

            private static int SwayGroup(SwayBone sway) {
                var path = sway.Path;
                if (sway.IsSkirt || path.Contains("skirt_") || path.Contains("skrt_")) {
                    return Skirt;
                }
                if (path.Contains("hair_")) {
                    return Hair;
                }
                return path.Contains("OPAI_") ? Chest : Accessory;
            }

            private PmxRigidBody CreateBody(PmxBone bone, SwayBone sway, Vector3 delta, int level) {
                var group = SwayGroup(sway);
                // A very small sphere has too little rotational inertia to control
                // a long lever. Taper the mass so tips cannot pull the roots loose.
                var radius = _scale * (group == Skirt ? 0.044f : Math.Max(0.064f, sway.Radius));
                var position = bone.InitialPosition + 0.5f * delta;
                var mass = 0.35f * (float)Math.Pow(0.5, Math.Min(level, 7));
                return new PmxRigidBody {
                    Name = bone.Name, NameEnglish = bone.NameEnglish,
                    BoneIndex = bone.BoneIndex,
                    GroupIndex = group,
                    Position = position,
                    KineticMode = KineticMode.Dynamic,
                    Mass = mass,
                    PositionDamping = 0.998f,
                    RotationDamping = group == Hair ? 0.9998f : 0.999f,
                    Friction = 0.1f,
                    BoundingBoxKind = BoundingBoxKind.Sphere,
                    BoundingBoxSize = new Vector3(radius, 0, 0)
                };
            }

            // Optional PMX "Other" sliders for shots where a hand, a high kick
            // or a fast turn gets past the collision shapes. All start at zero.
            internal IEnumerable<PmxMorph> CreateClearanceMorphs(PmxModel model) {
                var groups = new int[model.Bones.Length];
                var roots = new float[groups.Length];
                foreach (var body in model.RigidBodies) {
                    if (body.GroupIndex == Skirt || body.GroupIndex == Hair) {
                        groups[body.BoneIndex] = body.GroupIndex;
                    }
                }
                foreach (var bone in model.Bones) {
                    var i = bone.BoneIndex;
                    var parent = bone.ParentIndex;
                    if (parent >= 0 && groups[parent] != 0 && (groups[i] == 0 || groups[i] == groups[parent])) {
                        groups[i] = groups[parent];
                        roots[i] = roots[parent];
                    } else {
                        roots[i] = bone.InitialPosition.Y;
                    }
                }

                var wide = new List<PmxBaseMorph>();
                var front = new List<PmxBaseMorph>();
                var outward = new List<PmxBaseMorph>();
                var back = new List<PmxBaseMorph>();
                var lift = new List<PmxBaseMorph>();
                for (var i = 0; i < model.Vertices.Length; ++i) {
                    var vertex = model.Vertices[i];
                    var p = vertex.Position;
                    var skirt = 0f;
                    var hair = 0f;
                    foreach (var w in vertex.BoneWeights) {
                        if (!w.IsValid) {
                            continue;
                        }
                        var depth = (roots[w.BoneIndex] - p.Y) / _scale;
                        if (groups[w.BoneIndex] == Skirt) {
                            skirt += w.Weight * MathHelper.Clamp(depth / 0.24f, 0f, 1f);
                        } else if (groups[w.BoneIndex] == Hair) {
                            hair += w.Weight * MathHelper.Clamp(depth / 0.18f, 0f, 1f);
                        }
                    }

                    // The model faces -Z in PMX. Fade offsets toward the waist
                    // and hair roots, leaving non-cloth and non-hair skin alone.
                    var radial = new Vector3(p.X, 0, p.Z);
                    if (skirt > 0f) {
                        wide.Add(new PmxVertexMorph { Index = i, Offset = radial * (0.35f * skirt) });
                        if (p.Z < 0) {
                            front.Add(new PmxVertexMorph { Index = i, Offset = Vector3.UnitZ * (0.50f * skirt * p.Z) });
                        }
                    }
                    if (hair > 0f) {
                        outward.Add(new PmxVertexMorph { Index = i, Offset = radial * (0.24f * hair) });
                        lift.Add(new PmxVertexMorph { Index = i, Offset = Vector3.UnitY * (0.04f * _scale * hair) });
                        if (p.Z > 0) {
                            var shift = Math.Min(p.Z * 0.7f, _scale * 0.08f);
                            back.Add(new PmxVertexMorph { Index = i, Offset = Vector3.UnitZ * (hair * shift) });
                        }
                    }
                }
                if (wide.Count > 0) yield return ClearanceMorph("SkirtWide", wide);
                if (front.Count > 0) yield return ClearanceMorph("SkirtFront", front);
                if (outward.Count > 0) yield return ClearanceMorph("HairOut", outward);
                if (back.Count > 0) yield return ClearanceMorph("HairBack", back);
                if (lift.Count > 0) yield return ClearanceMorph("HairLift", lift);
            }

            private static PmxMorph ClearanceMorph(string name, List<PmxBaseMorph> offsets) {
                return new PmxMorph {
                    Name = name, NameEnglish = name, Panel = 4,
                    OffsetKind = MorphOffsetKind.Vertex, Offsets = offsets.ToArray()
                };
            }

            // Put the contact near the hem. Move its center outside the leg
            // capsule, preserving the front/back split at the center seam.
            private Vector3 FitSkirt(PmxRigidBody body, PmxBone bone, float span, PmxRigidBody[] thighs) {
                var center = 0.5f * (thighs[0].Position + thighs[1].Position);
                var position = center + 0.85f * (body.Position - center);
                position.Y = bone.InitialPosition.Y - 0.84f * span;
                var leg = thighs[position.X < center.X ? 0 : 1];
                var radius = Math.Min(0.10f * _scale, span * 0.3f);
                var clearance = leg.BoundingBoxSize.X + radius + 0.0056f * _scale;
                var delta = position - leg.Position;
                delta.Y = 0;
                if (delta.Length < clearance) {
                    if (Math.Abs(position.X - center.X) <= Math.Abs(leg.Position.X - center.X)) {
                        var depth = (float)Math.Sqrt(Math.Max(0, clearance * clearance - delta.X * delta.X));
                        position.Z = leg.Position.Z + (delta.Z < 0 ? -depth : depth);
                    } else {
                        var offset = delta.Normalized() * clearance;
                        position.X = leg.Position.X + offset.X;
                        position.Z = leg.Position.Z + offset.Z;
                    }
                }
                body.Position = position;
                body.BoundingBoxSize = new Vector3(radius, 0, 0);
                return position - center;
            }

            private void EnableContact(PmxRigidBody body, int group, List<PmxRigidBody> colliders) {
                foreach (var capsule in colliders) {
                    if (capsule.GroupIndex != group) {
                        continue;
                    }

                    var pitch = capsule.RotationAngles.X;
                    var roll = capsule.RotationAngles.Z;
                    var axis = new Vector3((float)(-Math.Sin(roll) * Math.Cos(pitch)),
                        (float)(Math.Cos(roll) * Math.Cos(pitch)), (float)Math.Sin(pitch));
                    var v = body.Position - capsule.Position;
                    var half = 0.5f * capsule.BoundingBoxSize.Y;
                    var nearest = axis * MathHelper.Clamp(Vector3.Dot(v, axis), -half, half);
                    var space = (v - nearest).Length - body.BoundingBoxSize.X - 0.005f * _scale;
                    var size = capsule.BoundingBoxSize;
                    if (group == Arms && space < size.X) {
                        size.X = Math.Min(size.X, Math.Max(0.028f * _scale, space - 0.0002f * _scale));
                        capsule.BoundingBoxSize = size;
                    }
                    if (space < size.X) {
                        return;
                    }
                }
                body.PassGroup.Block(group);
            }

            private static PmxJoint CreateJoint(PmxBone bone, PmxRigidBody body, SwayBone sway, int level, int parentIndex,
                int bodyIndex, Vector3? panel) {
                // PMX angles are radians. Keep translation locked at the bone pivot,
                // allow small twisting about Y, and return toward the bind pose.
                float swing;
                switch (body.GroupIndex) {
                    case Hair:
                        // Limits accumulate along a strand. Give upward-facing
                        // roots less freedom so a ponytail cannot flip over.
                        swing = level == 0 && body.Position.Y > bone.InitialPosition.Y ? 3f : 6f;
                        break;
                    case Skirt:
                        swing = 22f;
                        break;
                    case Chest:
                        swing = 3f;
                        break;
                    default:
                        swing = 8f;
                        break;
                }

                if (sway.HasAngleLimit) {
                    var extent = Math.Max(Math.Max(Math.Abs(sway.MinYAngle), Math.Abs(sway.MaxYAngle)),
                        Math.Max(Math.Abs(sway.MinZAngle), Math.Abs(sway.MaxZAngle)));
                    swing = Math.Min(swing, extent);
                }
                const float rad = MathHelper.Pi / 180f;
                var upper = new Vector3(swing, Math.Min(3f, swing / 3f), swing) * rad;
                var lower = -upper;
                if (panel.HasValue) {
                    // Front panels must ride up with the knee instead of
                    // slipping around it. Side panels may open outwards.
                    var v = panel.Value;
                    if (Math.Abs(v.Z) > 0.55f * Math.Abs(v.X)) {
                        upper = new Vector3(48f * rad, 0.05f, 2f * rad);
                        lower = -upper;
                    } else {
                        upper = new Vector3(2f * rad, 0.05f, (v.X > 0 ? 2f : 48f) * rad);
                        lower = new Vector3(-upper.X, -upper.Y, (v.X > 0 ? -48f : -2f) * rad);
                    }
                }
                // Scale by inertia about the pivot, bounded by the sphere's own
                // inertia so that long bones don't produce unstable springs.
                var radius = body.BoundingBoxSize.X;
                var inertia = 0.4f * radius * radius;
                var maxStiffness = panel.HasValue ? 1500f : body.GroupIndex == Skirt ? 2300f : 1750f;
                var spring = body.Mass * Math.Min(600f * ((body.Position - bone.InitialPosition).LengthSquared + inertia), maxStiffness * inertia);
                // At exactly zero offset some Bullet 6DoF solvers skip a resting
                // constraint for a step. Equal limits still allow no travel.
                var pivotOffset = new Vector3(0.000001f);
                return new PmxJoint {
                    Name = body.Name, NameEnglish = body.NameEnglish,
                    Kind = JointKind.Spring6Dof,
                    BodyIndex1 = parentIndex, BodyIndex2 = bodyIndex,
                    Position = bone.InitialPosition,
                    LowerTranslationLimit = pivotOffset,
                    UpperTranslationLimit = pivotOffset,
                    LowerRotationLimit = lower,
                    UpperRotationLimit = upper,
                    RotationSpringConstants = new Vector3(spring)
                };
            }
        }
    }
}
