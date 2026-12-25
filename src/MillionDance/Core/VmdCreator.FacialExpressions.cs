using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Runtime.CompilerServices;
using Imas.Data.Serialized;
using JetBrains.Annotations;
using OpenMLTD.MillionDance.Entities.Vmd;
using OpenMLTD.MillionDance.Extensions;
using OpenMLTD.MillionDance.Utilities;

namespace OpenMLTD.MillionDance.Core {
    partial class VmdCreator {

        [NotNull]
        public VmdMotion CreateLipSync([CanBeNull] ScenarioObject baseScenario, int formationNumber, bool ignoreSingControl) {
            VmdFacialFrame[] frames;

            if (ProcessFacialFrames && baseScenario != null) {
                frames = CreateLipSyncFrames(baseScenario, formationNumber, ignoreSingControl);
            } else {
                frames = null;
            }

            return new VmdMotion(ModelName, null, frames, null, null, null);
        }

        [NotNull]
        public VmdMotion CreateFacialExpressions([CanBeNull] ScenarioObject facialExpr, int formationNumber) {
            VmdFacialFrame[] frames;

            if (ProcessFacialFrames && facialExpr != null) {
                frames = CreateFacialExpressionFrames(facialExpr, formationNumber);
            } else {
                frames = null;
            }

            return new VmdMotion(ModelName, null, frames, null, null, null);
        }

        [NotNull, ItemNotNull]
        private VmdFacialFrame[] CreateLipSyncFrames([NotNull] ScenarioObject lipSync, int formationNumber, bool ignoreSingControl) {
            var frameList = new List<VmdFacialFrame>();

            var lipSyncControls = lipSync.Scenario.WhereToArray(s => s.Type == ScenarioDataType.LipSync);

            EventScenarioData[] singControls;
            double[] singControlTimes;

            if (ignoreSingControl) {
                singControls = Array.Empty<EventScenarioData>();
                singControlTimes = Array.Empty<double>();
            } else {
                var singControlList = lipSync.Scenario.WhereToList(s => s.Type == ScenarioDataType.SingControl);

                // Make sure the events are sorted.
                singControlList.Sort((s1, s2) => s1.AbsoluteTime.CompareTo(s2.AbsoluteTime));

                singControls = singControlList.ToArray();
                singControlTimes = singControls.SelectToArray(s => s.AbsoluteTime);
            }

            Trace.Assert(lipSyncControls.Length > 0, "Lip-sync controls should exist.");
            Trace.Assert(lipSyncControls[0].Param == (int)LipCode.Closed, "The first control op should be 54.");
            Trace.Assert(lipSyncControls[lipSyncControls.Length - 1].Param == (int)LipCode.Closed, "The last control op should be 54.");

            var lastFrameTime = float.NaN;

            for (var i = 0; i < lipSyncControls.Length; i++) {
                var sync = lipSyncControls[i];

                Debug.Assert(sync != null, nameof(sync) + " != null");

                var currentTime = (float)sync.AbsoluteTime;

                if (currentTime < 0) {
                    // Some facial control frames have negative time (e.g. scrobj_s02ann), which eventually leads to negative frame indices when writing VMD file.
                    // MMM interprets this as uint64 (read int32 -> convert to int64 -> unchecked convert to uint64), MMD interprets this as int32.
                    // Both of them crash on negative frame indices. We have to avoid that.
                    continue;
                }

                if (float.IsNaN(lastFrameTime) && !currentTime.Equals(0)) {
                    // Manually insert a silence frame at the beginning.
                    AddSilenceFrame(frameList, 0);
                }

                var isSinging = IsSingingAt(singControls, singControlTimes, sync.AbsoluteTime, formationNumber);
                var shouldUpdateLastFrameTime = true;

                if (isSinging) {
                    var lipCode = (LipCode)sync.Param;

                    switch (lipCode) {
                        case LipCode.A:
                        case LipCode.I:
                        case LipCode.U:
                        case LipCode.E:
                        case LipCode.O:
                        case LipCode.N: {
                            // The whole song ends with a "mouse-closed" (54) op.
                            Debug.Assert(i < lipSyncControls.Length - 1, "The song should end with control op 54 (mouse closed).");
                            // The whole song starts with a "mouse-closed" (54) op.
                            Debug.Assert(i > 0, "The song should start with control op 54 (mouse closed).");

                            string morphName;

                            switch (lipCode) {
                                case LipCode.A:
                                    morphName = "M_a";
                                    break;
                                case LipCode.I:
                                    morphName = "M_i";
                                    break;
                                case LipCode.U:
                                    morphName = "M_u";
                                    break;
                                case LipCode.E:
                                    morphName = "M_e";
                                    break;
                                case LipCode.O:
                                    morphName = "M_o";
                                    break;
                                case LipCode.N:
                                    morphName = "M_n";
                                    break;
                                default:
                                    throw new ArgumentOutOfRangeException(nameof(lipCode), lipCode, "Not possible.");
                            }

                            var prevFrame = FindPreviousActiveLipSyncFrame(lipSyncControls, i);

                            if (prevFrame == null) {
                                throw new KeyNotFoundException($"Cannot find the previous active lip sync frame of frame at {sync.AbsoluteTime.ToString(CultureInfo.InvariantCulture)}.");
                            }

                            var prevTime = (float)prevFrame.AbsoluteTime;

                            if (currentTime - prevTime > LipTransitionTime) {
                                frameList.Add(CreateFacialFrame(currentTime - LipTransitionTime, morphName, 0));
                            } else {
                                frameList.Add(CreateFacialFrame(prevTime, morphName, 0));
                            }

                            frameList.Add(CreateFacialFrame(currentTime, morphName, 1));

                            var nextFrame = FindNextActiveLipSyncFrame(lipSyncControls, i);

                            if (nextFrame == null) {
                                throw new KeyNotFoundException($"Cannot find the next active lip sync frame of frame at {sync.AbsoluteTime.ToString(CultureInfo.InvariantCulture)}.");
                            }

                            var nextTime = (float)nextFrame.AbsoluteTime;

                            if (nextTime - currentTime > LipTransitionTime) {
                                frameList.Add(CreateFacialFrame(nextTime - LipTransitionTime, morphName, 1));
                                frameList.Add(CreateFacialFrame(nextTime, morphName, 0));
                            } else {
                                frameList.Add(CreateFacialFrame(nextTime, morphName, 0));
                            }

                            break;
                        }
                        case LipCode.Closed: {
                            AddSilenceFrame(frameList, currentTime);
                            break;
                        }
                        // Don't generate frames for these control codes(?)
                        case LipCode.Control1:
                        case LipCode.Control2:
                        case LipCode.Control3:
                        case LipCode.Control4:
                        case LipCode.Control5: {
                            shouldUpdateLastFrameTime = false;
                            break;
                        }
                        default:
                            throw new ArgumentOutOfRangeException(nameof(lipCode), lipCode, "Invalid lip code.");
                    }
                } else {
                    // Muted
                    AddSilenceFrame(frameList, currentTime);
                }

                if (shouldUpdateLastFrameTime) {
                    lastFrameTime = currentTime;
                }
            }

            return UniqueFacialFrames(frameList);
        }

        private void AddSilenceFrame([NotNull, ItemNotNull] List<VmdFacialFrame> frameList, float currentTime) {
            frameList.Add(CreateFacialFrame(currentTime, "M_a", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_i", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_u", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_e", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_o", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_n", 0));
        }

        [CanBeNull]
        private static EventScenarioData FindNextActiveLipSyncFrame([NotNull, ItemNotNull] EventScenarioData[] controls, int currentIndex) {
            var controlPointCount = controls.Length;

            for (var i = currentIndex + 1; i < controlPointCount; i += 1) {
                var frame = controls[i];
                var lipCode = (LipCode)frame.Param;

                if (DoesLipCodeInfluenceLipMorph(lipCode)) {
                    return frame;
                }
            }

            return null;
        }

        [CanBeNull]
        private static EventScenarioData FindPreviousActiveLipSyncFrame([NotNull, ItemNotNull] EventScenarioData[] controls, int currentIndex) {
            for (var i = currentIndex - 1; i >= 0; i -= 1) {
                var frame = controls[i];
                var lipCode = (LipCode)frame.Param;

                if (DoesLipCodeInfluenceLipMorph(lipCode)) {
                    return frame;
                }
            }

            return null;
        }

        // Some codes influence lip morphs and make the character "moves" her mouth.
        // Other seem to have no direct effect on this. But they may be meta-controls. Who knows?
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        private static bool DoesLipCodeInfluenceLipMorph(LipCode code) {
            switch (code) {
                case LipCode.A:
                case LipCode.I:
                case LipCode.U:
                case LipCode.E:
                case LipCode.O:
                case LipCode.N:
                case LipCode.Closed:
                    return true;
                case LipCode.Control1:
                case LipCode.Control2:
                case LipCode.Control3:
                case LipCode.Control4:
                case LipCode.Control5:
                    return false;
                default:
                    throw new ArgumentOutOfRangeException(nameof(code), code, "Invalid lip code.");
            }
        }

        [NotNull, ItemNotNull]
        private VmdFacialFrame[] CreateFacialExpressionFrames([NotNull] ScenarioObject facialExpr, int formationNumber) {
            var frameList = new List<VmdFacialFrame>();

            // At a scene cut multiple events can share a timestamp. Only the final state is visible.
            var controls = facialExpr.Scenario
                .Where(s => s.Type == ScenarioDataType.FacialExpression && s.Idol == formationNumber - 1)
                .GroupBy(s => s.AbsoluteTime).Select(g => g.Last()).OrderBy(s => s.AbsoluteTime);

            var mappings = _conversionConfig.FacialExpressionMappings;
            var missing = new HashSet<int>();
            EventScenarioData previous = null;
            IReadOnlyDictionary<string, float> previousValues = null;

            foreach (var exp in controls) {
                var time = (float)exp.AbsoluteTime;
                if (!mappings.TryGetValue(exp.Param, out var values)) {
                    if (missing.Add(exp.Param)) {
                        Trace.TraceWarning("Facial expression key {0} is missing. Using the default expression.", exp.Param);
                    }
                    values = mappings[0];
                }

                var blinkChanged = previous != null && previous.EyeClosed != exp.EyeClosed;
                var expressionChanged = previous != null && previous.Param != exp.Param;
                if (blinkChanged || expressionChanged) {
                    var lastTime = (float)previous.AbsoluteTime;
                    var blinkStart = Math.Max(lastTime, time - HalfEyeBlinkTime);
                    var expressionStart = Math.Max(lastTime, time - FacialExpressionTransitionTime);

                    if (blinkChanged) {
                        frameList.Add(CreateFacialFrame(blinkStart, "E_metoji_r", previous.EyeClosed ? 1 : 0));
                        frameList.Add(CreateFacialFrame(blinkStart, "E_metoji_l", previous.EyeClosed ? 1 : 0));
                    }
                    foreach (var kv in previousValues) {
                        if (EyesFilteredMorphs.Contains(kv.Key)) {
                            continue;
                        }
                        var eye = EyesAffectedMorphs.Contains(kv.Key);
                        if (expressionChanged || eye) {
                            var start = eye && blinkChanged ? blinkStart : expressionStart;
                            frameList.Add(CreateFacialFrame(start, kv.Key, eye && previous.EyeClosed ? 0 : kv.Value));
                        }
                    }
                }

                // Explicit zeros prevent a wink interpolating through a blink. Cross-fade both
                // eyelid shapes on the same frames so the lid cannot be closed twice.
                frameList.Add(CreateFacialFrame(time, "E_metoji_r", exp.EyeClosed ? 1 : 0));
                frameList.Add(CreateFacialFrame(time, "E_metoji_l", exp.EyeClosed ? 1 : 0));
                foreach (var kv in values) {
                    if (!EyesFilteredMorphs.Contains(kv.Key)) {
                        var suppress = exp.EyeClosed && EyesAffectedMorphs.Contains(kv.Key);
                        frameList.Add(CreateFacialFrame(time, kv.Key, suppress ? 0 : kv.Value));
                    }
                }

                previous = exp;
                previousValues = values;
            }

            return UniqueFacialFrames(frameList);
        }

        // Adjacent syllables can set two different weights for one key at the same frame.
        private static VmdFacialFrame[] UniqueFacialFrames(List<VmdFacialFrame> frames) {
            return frames.GroupBy(f => (f.FacialExpressionName, f.FrameIndex))
                .Select(g => g.Last()).OrderBy(f => f.FrameIndex).ToArray();
        }

        [NotNull]
        private VmdFacialFrame CreateFacialFrame(float time, [NotNull] string mltdTruncMorphName, float value) {
            var n = (int)(time * FrameRate.Mltd);
            int frameIndex;

            if (_conversionConfig.Transform60FpsTo30Fps) {
                frameIndex = n / 2;
            } else {
                frameIndex = n;
            }

            string expressionName;

            if (_conversionConfig.TranslateFacialExpressionNamesToMmd) {
                expressionName = MorphUtils.LookupMorphName(mltdTruncMorphName);
            } else {
                expressionName = mltdTruncMorphName;
            }

            var frame = new VmdFacialFrame(frameIndex, expressionName);
            frame.Weight = value;

            return frame;
        }

        private static bool IsSingingAt([NotNull, ItemNotNull] EventScenarioData[] singControls, [NotNull] double[] singControlTimes, double lipSyncTime, int formationNumber) {
            const bool isSingingByDefault = true;

            Debug.Assert(singControls.Length == singControlTimes.Length);

            var muteControlPointCount = singControls.Length;

            if (muteControlPointCount == 0) {
                // In general, this case shouldn't happen.
                return isSingingByDefault;
            }

            var index = Array.BinarySearch(singControlTimes, lipSyncTime);
            EventScenarioData control;

            if (index >= 0) {
                control = singControls[index];
            } else {
                index = ~index;

                // MSDN:
                // If value is not found and value is less than one or more elements in array,
                // the negative number returned is the bitwise complement of the index of the
                // first element that is larger than value. If value is not found and value is
                // greater than all elements in array, the negative number returned is the
                // bitwise complement of (the index of the last element plus 1).
                if (index == 0) {
                    // lipSyncTime is earlier than the first control point
                    return isSingingByDefault;
                } else {
                    // index points to the next control point (maybe it does not exist, i.e.
                    // index equals the array length), and we should take the one before that.
                    control = singControls[index - 1];
                }
            }

            var isSinging = control.IsSinging;
            Debug.Assert(isSinging.Length >= formationNumber);

            return isSinging[formationNumber - 1];
        }

        [NotNull, ItemNotNull]
        private static readonly HashSet<string> EyesFilteredMorphs = new HashSet<string> {
            "E_metoji_l",
            "E_metoji_r",
        };

        // Used to skip generating animation frame while eyes are closed.
        [NotNull, ItemNotNull]
        private static readonly HashSet<string> EyesAffectedMorphs = new HashSet<string> {
            "E_wink_l",
            "E_wink_r",
            "E_open_l",
            "E_open_r",
        };

        private const float LipTransitionTime = 0.1f;

        // Wikipedia:
        // The duration of a blink is on average 100–150 milliseconds according to UCL researcher and
        // between 100–400 ms according to the Harvard Database of Useful Biological Numbers.
        //
        // Since we should consider both 30fps and 60fps, the minimum resolution for halfEyeBlinkTime is
        // 1/30s (0.0333s).
        private const float HalfEyeBlinkTime = 0.120f / 2;

        private const float FacialExpressionTransitionTime = 0.1f;

        private enum LipCode {

            A = 0,

            I = 1,

            U = 2,

            E = 3,

            O = 4,

            N = 50,

            Closed = 54,

            // Control codes(?) below

            // アライブファクター (alivef) idol 1 at frame 5481 @60fps, kind of... interpolation(?) between "わ" and "た"
            Control1 = 55,

            // アライブファクター (alivef) idol 2 at frame 1383 @60fps, during the pronunciation of "ち"
            Control2 = 56,

            // アライブファクター (alivef) idol 1 at frame 6207 @60fps, pronouncing "す"
            Control3 = 57,

            // s03tmg also uses 58 and 59 between vowel keys. Treat these like other transition cues.
            Control4 = 58,

            Control5 = 59,

        }

    }
}
