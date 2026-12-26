using System.Linq;
using Imas.Data.Serialized;
using JetBrains.Annotations;

namespace OpenMLTD.MillionDance.Entities.Extensions {
    internal static class ScenarioObjectExtensions {

        // Layer 0 is shared. Other layers belong to separate appeal variants.
        public static bool IsForAppeal(this EventScenarioData cue, AppealType appealType) {
            return cue.Layer == 0 || cue.Layer == (int)appealType;
        }

        public static bool HasLipSyncEvents([NotNull] this ScenarioObject scrobj, AppealType appealType) {
            return scrobj.Scenario.Any(e => e.Type == ScenarioDataType.LipSync && e.IsForAppeal(appealType));
        }

        public static bool HasFacialExpressionEvents([NotNull] this ScenarioObject scrobj, AppealType appealType, int formationNumber) {
            return scrobj.Scenario.Any(e => e.Type == ScenarioDataType.FacialExpression &&
                e.Idol == formationNumber - 1 && e.IsForAppeal(appealType));
        }

        public static bool HasFormationChangeEvents([NotNull] this ScenarioObject scrobj) {
            foreach (var obj in scrobj.Scenario) {
                if (obj.Type == ScenarioDataType.FormationChange) {
                    return true;
                }
            }

            return false;
        }

        public static bool HasSeekFrameEvents([NotNull] this ScenarioObject scrobj) {
            foreach (var obj in scrobj.Scenario) {
                if (obj.Type == ScenarioDataType.DanceAnimationSeekFrame) {
                    return true;
                }
            }

            return false;
        }

    }
}
